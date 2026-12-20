#!/usr/bin/env bash
# Stage 1: record the repository baseline. Changes no application code.
# Usage: scripts/factory/preflight.sh
source "$(dirname "$0")/lib.sh"
load_env
OUT="$ROOT/docs/baseline.md"
LOG="$(mktemp)"
mkdir -p "$ROOT/docs"

info "Recording baseline for $ROOT"
{
  echo "# Baseline"
  echo
  echo "- Recorded: $(utc_now)"
  echo "- Branch: $(git -C "$ROOT" rev-parse --abbrev-ref HEAD)"
  echo "- Commit: $(git -C "$ROOT" rev-parse HEAD)"
  echo "- Working tree clean: $([[ -z "$(git -C "$ROOT" status --porcelain)" ]] && echo yes || echo no)"
  echo
  echo "## Tools"
  for t in git gh claude jq; do
    if command -v "$t" >/dev/null 2>&1; then echo "- $t: $("$t" --version 2>/dev/null | head -1)"; else echo "- $t: MISSING"; fi
  done
  echo
  echo "## Checks"
  echo
  echo "| Check | Command | Exit code |"
  echo "| --- | --- | --- |"
} > "$OUT"

: > "$LOG"
failed=0
for pair in "setup:$SETUP_CMD" "build:$BUILD_CMD" "lint:$LINT_CMD" "typecheck:$TYPECHECK_CMD" "test:$TEST_CMD"; do
  run_check "${pair%%:*}" "${pair#*:}" "$LOG" || failed=1
done
cat "$LOG" >> "$OUT"
{
  echo
  echo "Existing failures must be understood before new changes enter the project."
  echo "Logs: $LOG.*.out"
} >> "$OUT"

info "Baseline written to docs/baseline.md"
[[ $failed -eq 0 ]] && ok "All configured checks pass" || fail "Some baseline checks fail (recorded, not fixed)"
exit 0
