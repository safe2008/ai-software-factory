#!/usr/bin/env bash
# factory checks: the gate runs this inside each job's worktree.
# A non-zero exit fails the gate and sends the job back to the builder.
# Replace the body below with this project's real checks.
set -euo pipefail

echo "factory/checks.sh is a stub — add this project's build / lint / typecheck / test commands."
# Examples:
#   go build ./... && go vet ./... && go test ./...
#   npm ci && npm run lint && npm run typecheck && npm test
exit 0
