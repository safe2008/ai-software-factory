#!/usr/bin/env python3
"""PostToolUse (Edit|Write): format a file the factory just wrote.

Go files get gofmt; web files get the frontend's prettier when it is
installed. Only files inside a job worktree are touched. Never blocks.
"""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

data = json.load(sys.stdin)
path = (data.get("tool_input") or {}).get("file_path")
if not path or not re.search(r"/\.worktrees/[^/]+/", str(Path(path).resolve())):
    sys.exit(0)
p = Path(path).resolve()
if p.suffix == ".go" and shutil.which("gofmt"):
    subprocess.run(["gofmt", "-w", str(p)], check=False)
elif p.suffix in {".ts", ".html", ".scss", ".css", ".json"}:
    root = next((a for a in p.parents if (a / "package.json").exists()), None)
    prettier = root / "node_modules" / ".bin" / "prettier" if root else None
    if prettier and prettier.exists():
        subprocess.run([str(prettier), "--write", str(p)], check=False, capture_output=True)
