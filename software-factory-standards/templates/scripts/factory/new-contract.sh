#!/usr/bin/env bash
# Stage 2: create docs/work-items/issue-<n>.md from the template.
# Usage: scripts/factory/new-contract.sh <issue-number> [--no-gh]
#   With gh installed and logged in, the issue title and body are read (read-only).
source "$(dirname "$0")/lib.sh"
ISSUE="${1:-}"; USE_GH=1
[[ "${2:-}" == "--no-gh" ]] && USE_GH=0
[[ "$ISSUE" =~ ^[0-9]+$ ]] || { echo "Usage: $0 <issue-number> [--no-gh]" >&2; exit 2; }

TPL="$ROOT/docs/work-items/TEMPLATE.md"
OUT="$ROOT/docs/work-items/issue-$ISSUE.md"
[[ -f "$TPL" ]] || { echo "Missing $TPL - run setup-factory.sh first" >&2; exit 2; }
if [[ -e "$OUT" ]]; then echo "$OUT already exists; not overwriting"; exit 0; fi

TITLE="TODO title"; BODY="TODO: describe the problem"
if [[ $USE_GH -eq 1 ]] && command -v gh >/dev/null 2>&1; then
  if J="$(cd "$ROOT" && gh issue view "$ISSUE" --json title,body 2>/dev/null)"; then
    TITLE="$(jq -r .title <<<"$J")"; BODY="$(jq -r '.body // ""' <<<"$J")"
  else
    echo "note: could not read issue #$ISSUE with gh; using placeholders" >&2
  fi
fi

BASE_SHA="$(git -C "$ROOT" rev-parse HEAD)"
ISSUE="$ISSUE" TITLE="$TITLE" BODY="$BODY" BASE_SHA="$BASE_SHA" \
  awk '{
    gsub(/__ISSUE__/, ENVIRON["ISSUE"]);
    if (index($0, "__TITLE__")) { sub(/__TITLE__/, ""); $0 = $0 ENVIRON["TITLE"] }
    if ($0 == "__BODY__") { print ENVIRON["BODY"]; next }
    if ($0 == "Baseline SHA:") { $0 = "Baseline SHA: " ENVIRON["BASE_SHA"] }
    print
  }' "$TPL" > "$OUT"
ok "Created ${OUT#$ROOT/} (Status: DRAFT). A human must set Status: APPROVED, then commit it."
