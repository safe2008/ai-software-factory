#!/usr/bin/env bash
# Stage 6: verify one candidate SHA against every quality gate.
# Usage: scripts/factory/check-gates.sh [candidate-sha]   (defaults to HEAD)
# Exit 0 = all gates pass. Exit 1 = a gate failed. Exit 3 = blocked (cannot verify).
source "$(dirname "$0")/lib.sh"
load_env
CAND="${1:-$(git -C "$ROOT" rev-parse HEAD)}"
CAND="$(git -C "$ROOT" rev-parse --verify "$CAND^{commit}" 2>/dev/null)" || { fail "Unknown commit: ${1:-HEAD}"; exit 3; }
EVID="$(git -C "$ROOT" rev-parse --git-dir)/factory-evidence-${CAND:0:12}.md"
case "$EVID" in /*) ;; *) EVID="$ROOT/$EVID" ;; esac

info "Verifying candidate $CAND"
[[ -z "$(git -C "$ROOT" status --porcelain)" ]] || { fail "Working tree is not clean"; exit 3; }
[[ "$(git -C "$ROOT" rev-parse HEAD)" == "$CAND" ]] || { fail "HEAD is not the candidate SHA"; exit 3; }
ok "Clean tree, HEAD == candidate"

if [[ -z "$TEST_CMD" ]]; then fail "TEST_CMD is empty in .claude/factory.env: verification BLOCKED"; exit 3; fi

{
  echo "# Verification evidence"
  echo
  echo "- Candidate SHA: $CAND"
  echo "- Recorded: $(utc_now)"
  echo
  echo "| Gate | Command | Exit code |"
  echo "| --- | --- | --- |"
} > "$EVID"

rc_all=0
for pair in "build:$BUILD_CMD" "lint:$LINT_CMD" "typecheck:$TYPECHECK_CMD" "test:$TEST_CMD"; do
  run_check "${pair%%:*}" "${pair#*:}" "$EVID" || rc_all=1
done

# Gates must not have changed the tree (e.g. formatters, generated files).
if [[ -n "$(git -C "$ROOT" status --porcelain)" ]]; then
  fail "Checks modified the working tree"; echo "- Checks modified the working tree: FAIL" >> "$EVID"; rc_all=1
fi

{
  echo
  echo "Reminders (manual, not automated here):"
  echo "- Every acceptance criterion exercised, against the real backend where applicable."
  echo "- New requirements have their own tests; no test weakened, skipped or deleted."
  echo "- Code review verdict must be PASS for this same SHA."
} >> "$EVID"

info "Evidence: $EVID"
if [[ $rc_all -eq 0 ]]; then ok "ALL GATES PASS for $CAND"; exit 0; else fail "GATES FAILED for $CAND"; exit 1; fi
