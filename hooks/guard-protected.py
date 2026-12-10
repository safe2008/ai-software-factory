#!/usr/bin/env python3
"""PreToolUse (Edit|Write): stop factory work from touching protected paths.

Only edits inside a job worktree (.worktrees/<job-id>/) are checked, so a
person's own session can still edit the protected files in the main checkout.
Exit 2 blocks the tool call and shows the message to the agent.
"""
import fnmatch
import json
import os
import re
import sys
from pathlib import Path

# The consuming repo the factory runs in (set by Claude Code for plugin hooks).
REPO = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path.cwd()).resolve()
CONFIG_PATH = REPO / "factory" / "config.json"

data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path")
# No target path, or a repo not yet initialised for the factory: nothing to guard.
if not path or not CONFIG_PATH.exists():
    sys.exit(0)
protected = json.loads(CONFIG_PATH.read_text()).get("protected_paths", [])
m = re.search(r"/\.worktrees/[^/]+/(.*)$", str(Path(path).resolve()))
if m and any(fnmatch.fnmatch(m.group(1), p) for p in protected):
    print(f"{m.group(1)} is a protected path: the factory must not change it. "
          "Tell the orchestrator instead.", file=sys.stderr)
    sys.exit(2)
