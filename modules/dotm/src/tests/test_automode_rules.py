"""claude-agent: two auto mode classifier entries, added to the live Claude settings.

Runs modules/claude-agent/ensure-automode-rules.sh against a fixture settings file, never the real
one. On a claude-agent-host Mac, Claude sessions in auto mode may push to and merge pull requests in
the user's own github.com/getfatday repositories without a prompt. The classifier reads autoMode
only from the user settings file, so the step must upsert its two entries there by label, keep
"$defaults" and everything else, never create the file, and leave a file it cannot read as it was.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / "modules" / "claude-agent" / "ensure-automode-rules.sh"
DEPLOY_YML = REPO / "playbooks" / "deploy.yml"
ENV_LABEL = "Source control (getfatday):"
ALLOW_LABEL = "Merging getfatday pull requests:"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")


def run(home):
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)


def labelled(items, label):
    return [x for x in items if isinstance(x, str) and x.startswith(label)]


@pytest.fixture
def home(tmp_path):
    (tmp_path / ".claude").mkdir()
    return tmp_path


@pytest.fixture
def settings(home):
    return home / ".claude" / "settings.json"


def test_creates_both_lists_with_defaults_and_keeps_everything_else(home, settings):
    before = {
        "theme": "dark",
        "permissions": {"allow": ["Bash(ls *)"], "deny": ["Bash(rm *)"]},
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]},
    }
    settings.write_text(json.dumps(before))
    settings.chmod(0o600)

    first = run(home)
    assert first.returncode == 0, first.stderr
    assert "changed=1" in first.stdout
    after = json.loads(settings.read_text())
    auto = after.pop("autoMode")
    assert after == before
    assert auto["environment"][0] == "$defaults" and len(labelled(auto["environment"], ENV_LABEL)) == 1
    assert auto["allow"][0] == "$defaults" and len(labelled(auto["allow"], ALLOW_LABEL)) == 1
    assert set(auto) == {"environment", "allow"}, "soft_deny and hard_deny stay on the built-in lists"
    assert settings.stat().st_mode & 0o777 == 0o600

    text = settings.read_text()
    second = run(home)
    assert second.returncode == 0, second.stderr
    assert "changed=0" in second.stdout
    assert settings.read_text() == text, "a second run rewrote the file"
    assert sorted(p.name for p in settings.parent.iterdir()) == ["settings.json"]


def test_appends_to_lists_the_user_already_has(home, settings):
    mine = {"autoMode": {
        "environment": ["$defaults", "Trusted internal domains: example.test"],
        "allow": ["My own exception: something"],
        "soft_deny": ["$defaults", "Never run migrations"],
    }}
    settings.write_text(json.dumps(mine))
    assert "changed=1" in run(home).stdout
    auto = json.loads(settings.read_text())["autoMode"]
    assert auto["environment"][:2] == mine["autoMode"]["environment"]
    assert auto["allow"][0] == "My own exception: something"
    assert "$defaults" not in auto["allow"], "a list the user wrote without $defaults is left that way"
    assert auto["soft_deny"] == mine["autoMode"]["soft_deny"]
    assert len(labelled(auto["allow"], ALLOW_LABEL)) == 1


def test_replaces_an_older_wording_in_place(home, settings):
    old = ALLOW_LABEL + " old wording"
    settings.write_text(json.dumps({"autoMode": {"allow": ["$defaults", old, "Other: rule"]}}))
    assert "changed=1" in run(home).stdout
    allow = json.loads(settings.read_text())["autoMode"]["allow"]
    assert old not in allow
    assert allow[0] == "$defaults" and allow[2] == "Other: rule"
    assert allow[1].startswith(ALLOW_LABEL) and len(labelled(allow, ALLOW_LABEL)) == 1


def test_the_entries_name_the_account_and_keep_the_hard_lines(home, settings):
    settings.write_text("{}")
    run(home)
    auto = json.loads(settings.read_text())["autoMode"]
    env = labelled(auto["environment"], ENV_LABEL)[0]
    allow = labelled(auto["allow"], ALLOW_LABEL)[0]
    assert "github.com/getfatday" in env and "github.com/getfatday" in allow
    for excluded in ("--admin", "force pushes", "approving a pull request", "outside github.com/getfatday"):
        assert excluded in allow
    script = SCRIPT.read_text()
    for wider in ("Bash(*)", "bypassPermissions", "defaultMode", "dangerously", "classifyAllShell"):
        assert wider not in script


def test_never_creates_the_settings_file(home):
    r = run(home)
    assert r.returncode == 0, r.stderr
    assert "changed=0" in r.stdout
    assert list((home / ".claude").iterdir()) == []


def test_leaves_a_symlinked_settings_file_alone(home, settings):
    real = home / "elsewhere.json"
    real.write_text("{}")
    settings.symlink_to(real)
    r = run(home)
    assert r.returncode == 0, r.stderr
    assert "changed=0" in r.stdout
    assert real.read_text() == "{}"


def test_leaves_an_unreadable_file_as_it_was(home, settings):
    settings.write_text("{not json")
    r = run(home)
    assert r.returncode != 0
    assert settings.read_text() == "{not json"
    assert sorted(p.name for p in settings.parent.iterdir()) == ["settings.json"]


def test_leaves_an_odd_automode_value_alone(home, settings):
    settings.write_text('{"autoMode": "off"}')
    r = run(home)
    assert r.returncode == 0, r.stderr
    assert "changed=0" in r.stdout
    assert settings.read_text() == '{"autoMode": "off"}'


def test_deploy_yml_runs_it_only_on_a_claude_agent_host():
    deploy = DEPLOY_YML.read_text()
    block = deploy[deploy.index("modules/claude-agent/ensure-automode-rules.sh"):]
    block = block[: block.index("- name:")] if "- name:" in block else block
    assert "'claude-agent-host' in dotm_capabilities" in block
    assert "failed_when: false" in block
    code = [line for line in SCRIPT.read_text().splitlines() if not line.lstrip().startswith("#")]
    assert not any("stat " in line for line in code), "stat's flags differ between macOS and Linux"
    assert "/Users/" not in SCRIPT.read_text()
