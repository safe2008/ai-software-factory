#!/usr/bin/env python3
"""SubagentStop: a builder may not stop with uncommitted changes.

Only checks a builder whose working directory is a job worktree. Exit 2 sends
the message back to the builder, which keeps working.
"""
import json
import re
import subprocess
import sys

data = json.load(sys.stdin)
if data.get("agent_type") != "builder" or data.get("stop_hook_active"):
    sys.exit(0)
cwd = data.get("cwd") or ""
if not re.search(r"/\.worktrees/[^/]+", cwd):
    sys.exit(0)
dirty = subprocess.run(["git", "status", "--porcelain"], cwd=cwd, capture_output=True, text=True).stdout.strip()
if dirty:
    print("The worktree has uncommitted changes. Commit and push them, then update build.md.", file=sys.stderr)
    sys.exit(2)
