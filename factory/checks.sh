#!/usr/bin/env bash
# The repo's checks. Exit 0 only when the branch is fit to review.
#
# The gate runs this script from the main checkout with the job's worktree as
# the working directory. Keep it fast, deterministic and non-interactive: no
# watch modes, no prompts, nothing that rewrites files.
#
# This repo holds a Go backend and an Angular frontend. The script finds each
# Go module (go.mod) and Node package (package.json) under the worktree and
# runs that ecosystem's checks. Until code lands it finds neither and passes.
# Node lint/typecheck/test/build run through `npm run <name> --if-present`, so
# define them as CI-safe scripts (no watch, no browser UI) in package.json;
# see AGENTS.md.
set -euo pipefail

root="$(pwd)"
found=0

# --- Go modules ---
while IFS= read -r gomod; do
  found=1
  dir="$(dirname "$gomod")"
  echo ">> go: $dir"
  (
    cd "$dir"
    unformatted="$(gofmt -l . || true)"
    if [ -n "$unformatted" ]; then
      echo "gofmt: these files need formatting:" >&2
      echo "$unformatted" >&2
      exit 1
    fi
    go vet ./...
    go build ./...
    go test ./...
  )
done < <(find "$root" -name go.mod -not -path '*/vendor/*' -not -path "$root/.worktrees/*")

# --- Node / Angular packages ---
while IFS= read -r pkg; do
  found=1
  dir="$(dirname "$pkg")"
  echo ">> node: $dir"
  (
    cd "$dir"
    if [ -f package-lock.json ]; then
      npm ci --no-audit --no-fund
    else
      npm install --no-audit --no-fund
    fi
    npm run lint --if-present
    npm run typecheck --if-present
    npm run build --if-present
    npm run test:ci --if-present
  )
done < <(find "$root" -name package.json -not -path '*/node_modules/*' -not -path "$root/.worktrees/*")

if [ "$found" -eq 0 ]; then
  echo "No Go module or Node package found under $root yet; nothing to check."
fi
