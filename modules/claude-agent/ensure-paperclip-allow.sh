#!/bin/sh
# Make sure one allow rule is in the user's Claude Code settings, and change nothing else.
#
# The rule lets agents that the Paperclip board runs on this Mac call Paperclip's own
# issue update script without a permission prompt. It allows that one script only, and
# sets no other permission.
#
# Idempotent. Prints added=1 when it added the rule, added=0 when it was already there or
# there was nothing to do. Never creates the settings file and never removes a rule.
set -eu

PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

if ! command -v jq >/dev/null 2>&1; then
  echo "added=0 reason=no-jq"
  exit 0
fi

settings="${CLAUDE_SETTINGS:-$HOME/.claude/settings.json}"
rule="Bash(bash \"$HOME/Paperclip/.paperclip-runtime/runs/*/workspace/.paperclip-runtime/claude/skills/.claude/skills/paperclip/scripts/paperclip-issue-update.sh\" *)"

if [ ! -f "$settings" ] || [ -L "$settings" ]; then
  echo "added=0 reason=no-regular-settings-file"
  exit 0
fi

if jq -e --arg r "$rule" '(.permissions.allow // []) | any(.[]; . == $r)' "$settings" >/dev/null; then
  echo "added=0 reason=present"
  exit 0
fi

tmp=$(mktemp "$settings.XXXXXX")
trap 'rm -f "$tmp"' EXIT
# cp -p gives the new file the old one's mode on macOS and Linux alike; the redirect keeps it.
cp -p "$settings" "$tmp"
jq --arg r "$rule" '.permissions.allow = ((.permissions.allow // []) + [$r])' "$settings" > "$tmp"
mv "$tmp" "$settings"
trap - EXIT
echo "added=1"
