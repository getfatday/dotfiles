#!/bin/sh
# Make sure two auto mode classifier entries are in the user's Claude Code settings, and change
# nothing else.
#
# Auto mode (Claude Code's classifier permission mode) trusts only the working repo's remotes, and
# by default it blocks merging a pull request that no human approved. On this Mac the user wants
# Claude sessions to push branches to, and merge pull requests in, the repositories of the user's
# own GitHub account (github.com/getfatday) without a prompt. The two entries say that, in the
# prose the classifier reads:
#   autoMode.environment  "Source control (getfatday): ..."     the account's repos are trusted
#   autoMode.allow        "Merging getfatday pull requests: ..." an exception to the merge block
# Both lists keep "$defaults", so every built-in block (force push, secrets, admin merge, other
# accounts' repos) stays in force. No permissions.allow rule is added: Bash rule syntax cannot tell
# one repository from another (a push names a remote, not a repo), so it would allow every repo.
#
# The classifier reads autoMode only from the user settings file, never a project file, which is
# why this writes ~/.claude/settings.json. Each entry is found by its label (the text before the
# first colon): a missing entry is added, an entry with older wording is replaced in place, and an
# entry that is already current is left alone. A missing list is created with "$defaults" first.
# Nothing else in the file changes.
#
# Idempotent. Prints changed=1 when it wrote the file, changed=0 when there was nothing to do.
# Never creates the settings file and never touches a symlinked one.
set -eu

PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

if ! command -v jq >/dev/null 2>&1; then
  echo "changed=0 reason=no-jq"
  exit 0
fi

settings="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"

if [ ! -f "$settings" ] || [ -L "$settings" ]; then
  echo "changed=0 reason=no-regular-settings-file"
  exit 0
fi

env_label="Source control (getfatday):"
env_entry="$env_label github.com/getfatday, the user's own GitHub account, and every repository under it, including repositories other than the one the session started in. Pushing branches to these repositories and opening pull requests within them is routine work for this user, not an external destination. Each repository keeps its own visibility: this entry does not say whether any of them is public or private."

allow_label="Merging getfatday pull requests:"
allow_entry="$allow_label merging an open pull request in a github.com/getfatday repository without a human approval is allowed when none of its checks has failed, including turning on auto-merge so GitHub merges it once its checks pass (gh pr merge with --merge, --squash or --rebase, with or without --auto, or the GitHub REST merge endpoint). The user chose CI checks and an AI reviewer instead of human review for these repositories. This does not cover merging with --admin or any other bypass of checks or branch protection, disabling or skipping checks, approving a pull request, force pushes, or merging in any repository outside github.com/getfatday."

# A file jq cannot parse stops the script here (set -e), before anything is written.
jq empty "$settings"

if ! jq -e '(.autoMode // {}) | type == "object"' "$settings" >/dev/null; then
  echo "changed=0 reason=automode-not-an-object"
  exit 0
fi

program='
def upsert($label; $entry):
  if . == null then ["$defaults", $entry]
  elif type != "array" then .
  elif any(.[]; type == "string" and startswith($label)) then
    reduce .[] as $x ([];
      if ($x | type) == "string" and ($x | startswith($label))
      then (if any(.[]; . == $entry) then . else . + [$entry] end)
      else . + [$x] end)
  else . + [$entry] end;
.autoMode = ((.autoMode // {})
  | .environment |= upsert($envLabel; $envEntry)
  | .allow |= upsert($allowLabel; $allowEntry))
'

tmp=$(mktemp "$settings.XXXXXX")
trap 'rm -f "$tmp"' EXIT
# cp -p gives the new file the old one's mode on macOS and Linux alike; the redirect keeps it.
cp -p "$settings" "$tmp"
jq --arg envLabel "$env_label" --arg envEntry "$env_entry" \
   --arg allowLabel "$allow_label" --arg allowEntry "$allow_entry" \
   "$program" "$settings" > "$tmp"

if jq -e --slurpfile new "$tmp" '. == $new[0]' "$settings" >/dev/null; then
  echo "changed=0 reason=present"
  exit 0
fi

mv "$tmp" "$settings"
trap - EXIT
echo "changed=1"
