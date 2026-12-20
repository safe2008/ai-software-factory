#!/usr/bin/env bash
# Stage 7: confirm what GitHub received. Read-only.
# Usage: scripts/factory/deliver-check.sh <pr-number|branch> <verified-sha>
source "$(dirname "$0")/lib.sh"
PR="${1:-}" SHA="${2:-}"
[[ -n "$PR" && -n "$SHA" ]] || { echo "Usage: $0 <pr-number|branch> <verified-sha>" >&2; exit 2; }
command -v gh >/dev/null || { fail "gh is not installed"; exit 3; }
SHA="$(git -C "$ROOT" rev-parse --verify "$SHA^{commit}")"
J="$(cd "$ROOT" && gh pr view "$PR" --json url,isDraft,baseRefName,headRefName,headRefOid)"
echo "$J" | jq .
rc=0
[[ "$(jq -r .isDraft <<<"$J")" == "true" ]] && ok "PR is a draft" || { fail "PR is not a draft"; rc=1; }
[[ "$(jq -r .headRefOid <<<"$J")" == "$SHA" ]] && ok "headRefOid matches the verified SHA" || { fail "headRefOid does not match $SHA - verify again"; rc=1; }
echo "Report GitHub CI results separately from local checks."
exit $rc
