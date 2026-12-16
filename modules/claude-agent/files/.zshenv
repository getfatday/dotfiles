# claude-agent module contribution to Zsh environment
# This file will be merged with the main .zshenv file

# Personal Claude Code token for headless sessions, read from 1Password (see config.yml).
# Runs only when the token is not already set, so child shells, tmux panes and Claude's own
# subprocesses inherit it instead of calling op again. The service-account token goes to this
# one op call and is never exported, so interactive `op` keeps using the desktop app (the
# op-agent-sign bootstrap refuses to run when OP_SERVICE_ACCOUNT_TOKEN is set). Any miss (no op,
# no Keychain item, 1Password unreachable) leaves the variable unset and prints nothing.
if [[ -z "$CLAUDE_CODE_OAUTH_TOKEN" ]]; then
  () {
    local opbin=${commands[op]:-/opt/homebrew/bin/op} sa tok
    [[ -x $opbin ]] || return 0
    sa=$(/usr/bin/security find-generic-password -a "$USER" -s op-service-account -w 2>/dev/null) || return 0
    [[ -n $sa ]] || return 0
    tok=$(OP_SERVICE_ACCOUNT_TOKEN=$sa OP_LOAD_DESKTOP_APP_SETTINGS=false \
      "$opbin" read 'op://Agent/mmuw5ypdzeandxuhfe4zaz2jg4/credential' 2>/dev/null </dev/null) || return 0
    [[ -n $tok ]] && export CLAUDE_CODE_OAUTH_TOKEN=$tok
    return 0
  }
fi
