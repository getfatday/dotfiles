"""claude-agent: one allow rule for Paperclip's issue update script, added to the live Claude settings.

Runs modules/claude-agent/ensure-paperclip-allow.sh against a fixture settings file, never the real
one. Agents the Paperclip board runs on a claude-agent-host Mac may call that one script without a
permission prompt. The Claude settings file itself stays local (it is not in this repo), so the step
must add the rule when it is missing, change nothing else, never create the file, never remove a
rule, and leave a file it cannot read exactly as it was.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[4]
SCRIPT = REPO / "modules" / "claude-agent" / "ensure-paperclip-allow.sh"
DEPLOY_YML = REPO / "playbooks" / "deploy.yml"

pytestmark = pytest.mark.skipif(shutil.which("jq") is None, reason="needs jq")


def rule_for(home):
    return (
        f'Bash(bash "{home}/Paperclip/.paperclip-runtime/runs/*/workspace/.paperclip-runtime/claude/'
        'skills/.claude/skills/paperclip/scripts/paperclip-issue-update.sh" *)'
    )


def run(home, settings=None):
    env = {"PATH": os.environ["PATH"], "HOME": str(home)}
    if settings is not None:
        env["CLAUDE_SETTINGS"] = str(settings)
    return subprocess.run(["sh", str(SCRIPT)], env=env, capture_output=True, text=True)


@pytest.fixture
def home(tmp_path):
    (tmp_path / ".claude").mkdir()
    return tmp_path


def test_adds_the_rule_once_and_keeps_everything_else(home):
    settings = home / ".claude" / "settings.json"
    before = {
        "theme": "dark",
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "true"}]}]},
        "permissions": {"allow": ["Bash(ls *)"], "deny": ["Bash(rm *)"]},
    }
    settings.write_text(json.dumps(before))
    settings.chmod(0o600)

    first = run(home)
    assert first.returncode == 0, first.stderr
    assert "added=1" in first.stdout
    after = json.loads(settings.read_text())
    assert after["permissions"]["allow"] == ["Bash(ls *)", rule_for(home)]
    after["permissions"]["allow"].pop()
    assert after == before
    assert list(after) == list(before), "key order changed"
    assert settings.stat().st_mode & 0o777 == 0o600

    text = settings.read_text()
    second = run(home)
    assert second.returncode == 0, second.stderr
    assert "added=0" in second.stdout
    assert settings.read_text() == text, "a second run rewrote the file"
    assert sorted(p.name for p in settings.parent.iterdir()) == ["settings.json"]


def test_creates_the_permissions_block_when_the_file_has_none(home):
    settings = home / ".claude" / "settings.json"
    settings.write_text('{"theme": "dark"}')
    assert "added=1" in run(home).stdout
    assert json.loads(settings.read_text()) == {"theme": "dark", "permissions": {"allow": [rule_for(home)]}}


def test_never_creates_the_settings_file(home):
    r = run(home)
    assert r.returncode == 0, r.stderr
    assert "added=0" in r.stdout
    assert list((home / ".claude").iterdir()) == []


def test_leaves_a_symlinked_settings_file_alone(home):
    real = home / "elsewhere.json"
    real.write_text("{}")
    (home / ".claude" / "settings.json").symlink_to(real)
    r = run(home)
    assert r.returncode == 0, r.stderr
    assert "added=0" in r.stdout
    assert real.read_text() == "{}"
    assert (home / ".claude" / "settings.json").is_symlink()


def test_leaves_an_unreadable_file_as_it_was(home):
    settings = home / ".claude" / "settings.json"
    settings.write_text("{not json")
    r = run(home)
    assert r.returncode != 0
    assert settings.read_text() == "{not json"
    assert sorted(p.name for p in settings.parent.iterdir()) == ["settings.json"]


def test_the_rule_allows_that_one_script_and_nothing_wider(home):
    settings = home / ".claude" / "settings.json"
    settings.write_text("{}")
    run(home)
    allow = json.loads(settings.read_text())["permissions"]["allow"]
    assert allow == [rule_for(home)]
    assert allow[0].startswith('Bash(bash "') and "paperclip-issue-update.sh" in allow[0]
    script = SCRIPT.read_text()
    for wider in ("Bash(*)", "printenv", "dangerously", "bypassPermissions", "defaultMode"):
        assert wider not in script


def test_deploy_yml_runs_it_only_on_a_claude_agent_host():
    deploy = DEPLOY_YML.read_text()
    block = deploy[deploy.index("modules/claude-agent/ensure-paperclip-allow.sh"):]
    assert "'claude-agent-host' in dotm_capabilities" in block
    assert "failed_when: false" in block
    assert "/Users/" not in SCRIPT.read_text(), "the home path is built from $HOME, not written out"


def test_keeps_the_file_mode_without_calling_stat(home):
    # `stat -f %Lp` is the macOS spelling and fails on Linux (GNU stat wants `-c %a`), which broke
    # this script on the Linux runner. The mode is carried over with cp -p, which both systems share.
    code = [line for line in SCRIPT.read_text().splitlines() if not line.lstrip().startswith("#")]
    assert not any("stat " in line for line in code), "stat's flags differ between macOS and Linux"
    settings = home / ".claude" / "settings.json"
    for mode in (0o600, 0o644, 0o640):
        settings.write_text("{}")
        settings.chmod(mode)
        r = run(home)
        assert r.returncode == 0, r.stderr
        assert "added=1" in r.stdout
        assert settings.stat().st_mode & 0o777 == mode
