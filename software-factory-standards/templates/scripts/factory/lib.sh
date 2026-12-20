#!/usr/bin/env bash
# Shared helpers for AI Software Factory scripts. Sourced, not run.
set -euo pipefail

factory_root() { git rev-parse --show-toplevel 2>/dev/null || { echo "Not inside a git repository" >&2; exit 2; }; }
ROOT="$(factory_root)"
ENV_FILE="$ROOT/.claude/factory.env"

load_env() {
  SETUP_CMD="" BUILD_CMD="" LINT_CMD="" TYPECHECK_CMD="" TEST_CMD="" BASE_BRANCH="main"
  if [[ -f "$ENV_FILE" ]]; then
    # shellcheck disable=SC1090
    source "$ENV_FILE"
  else
    echo "warning: $ENV_FILE not found; all check commands are empty" >&2
  fi
}

utc_now() { date -u +%Y-%m-%dT%H:%M:%SZ; }
info()  { printf '\033[1;34m==>\033[0m %s\n' "$*"; }
ok()    { printf '\033[1;32m ok\033[0m %s\n' "$*"; }
fail()  { printf '\033[1;31mFAIL\033[0m %s\n' "$*"; }

# run_check NAME CMD LOGFILE -> prints a markdown row, returns the command's exit code
run_check() {
  local name="$1" cmd="$2" log="$3" rc
  if [[ -z "$cmd" ]]; then
    echo "| $name | (not configured) | n/a |" >> "$log"
    return 0
  fi
  info "$name: $cmd"
  set +e
  ( cd "$ROOT" && bash -c "$cmd" ) > "$log.$name.out" 2>&1
  rc=$?
  set -e
  echo "| $name | \`$cmd\` | $rc |" >> "$log"
  if [[ $rc -eq 0 ]]; then ok "$name (exit 0)"; else fail "$name (exit $rc) - see $log.$name.out"; fi
  return $rc
}
