#!/usr/bin/env bash
# AI Software Factory - repository setup
# Scaffolds a git repository to the AI Software Factory standards:
#   .claude/agents/ (6 roles), .claude/settings.json, .claude/factory.env, CLAUDE.md,
#   docs/work-items/TEMPLATE.md, docs/templates/{handoff,pr-body}.md,
#   docs/agent-workflow.md, docs/factory-metrics.md,
#   .github/workflows/ai-team.yml, scripts/factory/*.sh, .gitignore entry.
#
# Safe to rerun: existing files are never overwritten unless --force is given,
# and then the old file is kept as <file>.bak-<timestamp>. Files that hold your
# own data (CLAUDE.md, .claude/factory.env, docs/factory-metrics.md) are never
# replaced, even with --force.
# It never commits, pushes, installs software, or contacts GitHub.
#
# Usage: ./setup-factory.sh [--repo PATH] [--dry-run] [--force] [--skip-workflow]
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TEMPLATES="$SCRIPT_DIR/templates"
REPO="."
DRY_RUN=0
FORCE=0
SKIP_WORKFLOW=0
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
created=0; unchanged=0; kept=0; replaced=0

usage() { sed -n '2,17p' "$0" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
  case "$1" in
    --repo) REPO="${2:?--repo needs a path}"; shift 2 ;;
    --dry-run|-n) DRY_RUN=1; shift ;;
    --force) FORCE=1; shift ;;
    --skip-workflow) SKIP_WORKFLOW=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

say()  { printf '%s\n' "$*"; }
act()  { if [[ $DRY_RUN -eq 1 ]]; then printf '[dry-run] %s\n' "$*"; else printf '%s\n' "$*"; fi; }

# --- Preconditions --------------------------------------------------------
[[ -d "$TEMPLATES" ]] || { echo "templates/ not found next to $0" >&2; exit 2; }
command -v git >/dev/null || { echo "git is required" >&2; exit 2; }
[[ -d "$REPO" ]] || { echo "No such directory: $REPO" >&2; exit 2; }
ROOT="$(git -C "$REPO" rev-parse --show-toplevel 2>/dev/null)" || {
  echo "$REPO is not inside a git repository. Run 'git init' (and make one commit) first." >&2; exit 2; }
git -C "$ROOT" rev-parse --verify HEAD >/dev/null 2>&1 || \
  say "warning: repository has no commits yet; worktrees need at least one commit."

say "AI Software Factory setup"
say "Target: $ROOT"
[[ $DRY_RUN -eq 1 ]] && say "Mode:   dry run (nothing will be written)"
[[ $FORCE -eq 1 ]] && say "Mode:   --force (differing files replaced, backups kept)"
say ""

say "Prerequisites (checked, not installed):"
for t in git gh claude jq; do
  if command -v "$t" >/dev/null 2>&1; then say "  ok      $t"; else say "  missing $t"; fi
done
say ""

# --- Copy templates -------------------------------------------------------
# Files that hold the user's own data: created if missing, never replaced.
USER_OWNED=" CLAUDE.md .claude/factory.env docs/factory-metrics.md "

install_file() {
  local rel="$1" src="$TEMPLATES/$1" dest="$ROOT/$1"
  if [[ ! -e "$dest" ]]; then
    act "create   $rel"
    if [[ $DRY_RUN -eq 0 ]]; then mkdir -p "$(dirname "$dest")"; cp "$src" "$dest"; fi
    created=$((created+1))
  elif cmp -s "$src" "$dest"; then
    say "same     $rel"; unchanged=$((unchanged+1))
  elif [[ "$USER_OWNED" == *" $rel "* ]]; then
    say "keep     $rel (holds your data; never replaced)"; kept=$((kept+1))
  elif [[ $FORCE -eq 1 ]]; then
    act "replace  $rel (backup: $rel.bak-$STAMP)"
    if [[ $DRY_RUN -eq 0 ]]; then cp -p "$dest" "$dest.bak-$STAMP"; cp "$src" "$dest"; fi
    replaced=$((replaced+1))
  else
    say "keep     $rel (yours differs; use --force to replace)"; kept=$((kept+1))
  fi
}

while IFS= read -r -d '' f; do
  rel="${f#"$TEMPLATES"/}"
  if [[ $SKIP_WORKFLOW -eq 1 && "$rel" == .github/workflows/* ]]; then say "skip     $rel (--skip-workflow)"; continue; fi
  install_file "$rel"
done < <(find "$TEMPLATES" -type f -print0 | sort -z)

# Helper scripts must be executable.
if [[ $DRY_RUN -eq 0 && -d "$ROOT/scripts/factory" ]]; then chmod +x "$ROOT"/scripts/factory/*.sh; fi

# --- .claude/settings.json: merge worktree.baseRef = head ----------------
SETTINGS="$ROOT/.claude/settings.json"
if [[ ! -e "$SETTINGS" ]]; then
  act "create   .claude/settings.json (worktree.baseRef = head)"
  if [[ $DRY_RUN -eq 0 ]]; then
    mkdir -p "$ROOT/.claude"
    printf '{\n  "worktree": {\n    "baseRef": "head"\n  }\n}\n' > "$SETTINGS"
  fi
  created=$((created+1))
elif command -v jq >/dev/null 2>&1; then
  if ! jq -e . "$SETTINGS" >/dev/null 2>&1; then
    say "keep     .claude/settings.json (not valid JSON; add \"worktree\": {\"baseRef\": \"head\"} by hand)"; kept=$((kept+1))
  elif [[ "$(jq -r '.worktree.baseRef // empty' "$SETTINGS")" == "head" ]]; then
    say "same     .claude/settings.json (worktree.baseRef already head)"; unchanged=$((unchanged+1))
  else
    act "merge    .claude/settings.json (set worktree.baseRef = head, keep everything else; backup kept)"
    if [[ $DRY_RUN -eq 0 ]]; then
      cp -p "$SETTINGS" "$SETTINGS.bak-$STAMP"
      tmp="$(mktemp)"; jq '.worktree = ((.worktree // {}) + {"baseRef": "head"})' "$SETTINGS" > "$tmp" && mv "$tmp" "$SETTINGS"
    fi
    replaced=$((replaced+1))
  fi
else
  if grep -q '"baseRef"[[:space:]]*:[[:space:]]*"head"' "$SETTINGS"; then
    say "same     .claude/settings.json"; unchanged=$((unchanged+1))
  else
    say "keep     .claude/settings.json (install jq to merge, or add \"worktree\": {\"baseRef\": \"head\"} by hand)"; kept=$((kept+1))
  fi
fi

# --- .gitignore: worktrees are never committed ----------------------------
GI="$ROOT/.gitignore"
if [[ -f "$GI" ]] && grep -qxF '.claude/worktrees/' "$GI"; then
  say "same     .gitignore (.claude/worktrees/ present)"; unchanged=$((unchanged+1))
else
  act "append   .gitignore (.claude/worktrees/)"
  if [[ $DRY_RUN -eq 0 ]]; then
    if [[ -s "$GI" && -n "$(tail -c1 "$GI")" ]]; then printf '\n' >> "$GI"; fi
    printf '# AI Software Factory: agent worktrees\n.claude/worktrees/\n' >> "$GI"
  fi
  created=$((created+1))
fi

# --- Summary ----------------------------------------------------------------
say ""
say "Summary: $created created, $replaced replaced/merged, $unchanged unchanged, $kept kept as yours."
[[ $DRY_RUN -eq 1 ]] && { say "Dry run only. Rerun without --dry-run to apply."; exit 0; }
cat <<NEXT

Next steps (nothing has been committed or pushed):
  1. Fill in .claude/factory.env (setup/build/lint/typecheck/test commands) and CLAUDE.md.
  2. scripts/factory/preflight.sh            # records docs/baseline.md
  3. git switch -c ai-team/issue-<n>         # integration branch
  4. scripts/factory/new-contract.sh <n>     # then a human sets Status: APPROVED
  5. Review with 'git diff', then commit the configuration and contract.
  6. claude --agent architect --model claude-opus-5-5 --effort medium
  7. Before delivery: scripts/factory/check-gates.sh <candidate-sha>
  8. After the first manual cycle: add ANTHROPIC_API_KEY as a repository secret
     (or run /install-github-app in Claude Code) to use .github/workflows/ai-team.yml.
NEXT
