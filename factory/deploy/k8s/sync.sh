#!/usr/bin/env bash
# Mirror factory/jobs, factory/loop and factory/retro/.last into the dashboard
# pod (real overlay). The backend notices the change and pushes it to open
# browsers, so the dashboard updates live.
# Pushes once, then again on every change. Files deleted locally are deleted
# in the pod too. Ctrl-C to stop.
#
#   factory/deploy/k8s/sync.sh            # watch (fswatch if installed, else poll)
#   factory/deploy/k8s/sync.sh --once     # sync once and exit
#
# Env: NS (default factory), INTERVAL (poll seconds, default 2)
set -euo pipefail

NS="${NS:-factory}"
INTERVAL="${INTERVAL:-2}"
FACTORY="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
DIRS=(jobs loop)

for d in "${DIRS[@]}"; do mkdir -p "$FACTORY/$d"; done
export COPYFILE_DISABLE=1   # no macOS ._ files in the tar

pod() {
  kubectl -n "$NS" get pod -l app=factory-dashboard \
    --field-selector=status.phase=Running \
    -o jsonpath='{.items[0].metadata.name}' 2>/dev/null
}

sync_once() {
  local p; p="$(pod)"
  [ -n "$p" ] || { echo "sync: no running pod in namespace $NS" >&2; return 1; }
  local items=("${DIRS[@]}")
  [ -f "$FACTORY/retro/.last" ] && items+=(retro/.last)
  tar -C "$FACTORY" -cf - "${items[@]}" | kubectl -n "$NS" exec -i "$p" -- tar -xf - -C /data
  # prune what no longer exists locally
  (cd "$FACTORY" && find "${DIRS[@]}" -type f | sort) |
    kubectl -n "$NS" exec -i "$p" -- sh -c '
      cd /data && cat > /tmp/keep
      find jobs loop -type f | sort | comm -13 /tmp/keep - | xargs -r rm -f
      find jobs loop -mindepth 1 -type d -empty -delete'
}

if [ "${1:-}" = "--once" ]; then sync_once; echo "synced"; exit 0; fi

sync_once && echo "synced $(date +%T)" || true
if command -v fswatch >/dev/null 2>&1; then
  echo "watching with fswatch"
  fswatch -o -l 0.5 "${DIRS[@]/#/$FACTORY/}" | while read -r _; do
    sync_once && echo "synced $(date +%T)" || true
  done
else
  echo "fswatch not found: polling every ${INTERVAL}s (brew install fswatch for instant sync)"
  while sleep "$INTERVAL"; do sync_once >/dev/null 2>&1 || true; done
fi
