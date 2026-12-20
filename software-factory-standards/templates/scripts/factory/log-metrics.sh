#!/usr/bin/env bash
# Append one run to docs/factory-metrics.md.
# Usage: scripts/factory/log-metrics.sh <issue> <elapsed-min> <cost-usd> <repair-cycles> <interventions> <first-pass yes|no> ["notes"]
source "$(dirname "$0")/lib.sh"
[[ $# -ge 6 ]] || { sed -n '3p' "$0" >&2; exit 2; }
ISSUE="$1" MIN="$2" COST="$3" REP="$4" HUM="$5" FIRST="$6" NOTES="${7:-}"
for n in "$ISSUE" "$MIN" "$REP" "$HUM"; do [[ "$n" =~ ^[0-9]+$ ]] || { echo "Not a whole number: $n" >&2; exit 2; }; done
[[ "$COST" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "Cost must be a number: $COST" >&2; exit 2; }
[[ "$FIRST" == yes || "$FIRST" == no ]] || { echo "first-pass must be yes or no" >&2; exit 2; }
F="$ROOT/docs/factory-metrics.md"
[[ -f "$F" ]] || { echo "Missing $F - run setup-factory.sh first" >&2; exit 2; }
NOTES="${NOTES//|/\/}"
echo "| $(date -u +%Y-%m-%d) | #$ISSUE | $MIN | $COST | $REP | $HUM | $FIRST | $NOTES |" >> "$F"
ok "Logged issue #$ISSUE to docs/factory-metrics.md"
