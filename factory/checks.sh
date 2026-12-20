#!/usr/bin/env bash
# The repo's checks. Exit 0 only when the branch is fit to review.
#
# The gate runs this script from the main checkout with the job's worktree as
# the working directory, and CI runs it from the repo root. Keep it fast,
# deterministic and non-interactive: no watch modes, no prompts, nothing that
# rewrites tracked files.
#
# This repo is the factory plugin itself: Python engine scripts and hooks,
# JSON manifests, agent prompts, eval cases and the dashboard backend.
# Needs python3 (3.9+) and pytest (`python3 -m pip install pytest`).
set -euo pipefail

root="$(pwd)"
cd "$root"
export PYTHONDONTWRITEBYTECODE=1

echo ">> python: compile scripts, hooks and the dashboard backend"
python_files=()
for f in scripts/* hooks/*.py factory/bin/* factory/dashboard/backend/*.py scripts/tests/*.py; do
  [ -f "$f" ] || continue
  case "$f" in
    *.py) python_files+=("$f") ;;
    *) head -n 1 "$f" | grep -q python && python_files+=("$f") ;;
  esac
done
python3 - "${python_files[@]}" <<'PY'
import sys
for path in sys.argv[1:]:
    with open(path, encoding="utf-8") as f:
        compile(f.read(), path, "exec")
print(f"compiled {len(sys.argv) - 1} files")
PY

echo ">> shell: syntax"
for f in factory/checks.sh templates/checks.sh; do
  bash -n "$f"
done

echo ">> json: manifests, config and eval cases"
python3 - <<'PY'
import json
from pathlib import Path

errors = []
manifests = [".claude-plugin/plugin.json", ".claude-plugin/marketplace.json", "hooks/hooks.json",
             ".claude/settings.json", "factory/config.json", "templates/config.json"]
for path in manifests:
    try:
        json.loads(Path(path).read_text())
    except Exception as e:  # noqa: BLE001 - report every bad file
        errors.append(f"{path}: {e}")

plugin = json.loads(Path(".claude-plugin/plugin.json").read_text())
for key in ("name", "version", "description"):
    if not plugin.get(key):
        errors.append(f".claude-plugin/plugin.json: missing {key}")

for path in ("factory/config.json", "templates/config.json"):
    cfg = json.loads(Path(path).read_text())
    for key in ("base_branch", "merge_method", "labels", "routing", "protected_paths"):
        if key not in cfg:
            errors.append(f"{path}: missing {key}")
    if "auto_merge" in cfg and not isinstance(cfg["auto_merge"], bool):
        errors.append(f"{path}: auto_merge must be true or false")

hooks = json.loads(Path("hooks/hooks.json").read_text())
for event, entries in hooks.get("hooks", {}).items():
    for entry in entries:
        for hook in entry.get("hooks", []):
            cmd = hook.get("command", "")
            for part in cmd.replace('"', " ").split():
                if part.startswith("${CLAUDE_PLUGIN_ROOT}/"):
                    target = Path(part.replace("${CLAUDE_PLUGIN_ROOT}/", ""))
                    if not target.exists():
                        errors.append(f"hooks/hooks.json ({event}): {target} does not exist")

cases = sorted(Path("factory/evals").glob("*/*/case.json"))
for case_json in cases:
    case = case_json.parent
    try:
        spec = json.loads(case_json.read_text())
    except Exception as e:  # noqa: BLE001
        errors.append(f"{case_json}: {e}")
        continue
    for key in ("output", "expect"):
        if not isinstance(spec.get(key), str) or not spec[key]:
            errors.append(f"{case_json}: needs a non-empty {key}")
    if not (case / "files").is_dir():
        errors.append(f"{case}: missing files/")
    if not Path("agents", f"{case.parent.name}.md").exists():
        errors.append(f"{case}: no agents/{case.parent.name}.md for this eval")

if errors:
    print("\n".join(errors))
    raise SystemExit(1)
print(f"{len(manifests)} manifests and {len(cases)} eval cases OK")
PY

echo ">> agents: front matter"
for f in agents/*.md; do
  head -n 1 "$f" | grep -qx -- '---' || { echo "$f: no front matter" >&2; exit 1; }
  name="$(sed -n 's/^name: *//p' "$f" | head -n 1)"
  [ "$name" = "$(basename "$f" .md)" ] || { echo "$f: name '$name' doesn't match the file name" >&2; exit 1; }
done

echo ">> tests: scripts/job state moves"
python3 -m unittest discover -s scripts/tests

echo ">> tests: dashboard backend"
if ! python3 -c "import pytest" 2>/dev/null; then
  echo "pytest is not installed: python3 -m pip install pytest" >&2
  exit 1
fi
python3 -m pytest -q -p no:cacheprovider factory/dashboard/backend

echo ">> evals: list every case (dry run, no tokens)"
CLAUDE_PROJECT_DIR="$root" python3 scripts/eval --dry-run
