#!/usr/bin/env python3
"""Simulate the factory so the dashboard has something to show.

Serves factory/dashboard.html from a throwaway directory with fake jobs/ that
advance on their own (intake → spec → build → gate → review → approve → merged,
with failed gates, review rounds and needs-human stops). It never touches the
real factory/jobs/.

Usage: python3 factory/sim.py [--port 8001] [--interval 3] [--seed N]
Open:  http://localhost:8001/dashboard.html
"""

import argparse
import functools
import http.server
import json
import random
import shutil
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEWERS = ["code", "security", "ux", "ui"]

SEED_JOBS = [
    ("001-dark-mode", "Add a dark mode toggle to the settings page", "low", "intake"),
    ("002-csv-export", "Export report tables as CSV", "medium", "spec"),
    ("003-rate-limit", "Rate limit the public API per token", "high", "build"),
    ("004-empty-states", "Friendly empty states for the project list", "low", "gate"),
    ("005-sso-login", "Sign in with company SSO", "high", "review"),
    ("006-audit-log", "Record admin actions in an audit log", "medium", "approve"),
    ("007-fix-typos", "Fix typos in onboarding copy", "low", "merged"),
]
NEXT = {"intake": "spec", "spec": "build", "build": "gate", "gate": "review",
        "review": "approve", "approve": "merging", "merging": "merged"}
NEW_TITLES = [
    ("copy-link", "Copy-link button on shared reports", "low"),
    ("pagination", "Paginate the activity feed", "medium"),
    ("webhooks", "Retry failed webhook deliveries", "high"),
    ("keyboard-nav", "Keyboard shortcuts for the board", "low"),
    ("avatar-upload", "Let users upload an avatar", "medium"),
]


def now():
    return datetime.now(timezone.utc)


def iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


class Sim:
    def __init__(self, root, rng):
        self.root, self.rng, self.lock = root / "jobs", rng, threading.Lock()
        self.jobs, self.pending, self.human_wait, self.issue = {}, {}, {}, 20
        self.root.mkdir()
        self.spare = list(NEW_TITLES)
        for jid, title, risk, stage in SEED_JOBS:
            self.add(jid, title, risk, stage)

    def path(self, jid, name):
        p = self.root / jid / name
        p.parent.mkdir(parents=True, exist_ok=True)
        return p

    def save(self, j):
        self.path(j["id"], "job.json").write_text(json.dumps(j, indent=2))

    def write(self, j, name, text):
        self.path(j["id"], name).write_text(text)

    def add(self, jid, title, risk, stage):
        self.issue += 1
        j = {
            "id": jid, "title": title, "stage": "intake", "round": 0,
            "issue": self.issue, "issue_url": None, "pr": None, "pr_url": None,
            "cost_usd": 0.0, "started": iso(now() - timedelta(minutes=self.rng.randint(1, 90))),
            "ended": None, "intake": {"risk": risk},
            "agents": {"reviewers": {r: "reviewer-" + r for r in REVIEWERS[: 2 if risk == "low" else 4]}},
        }
        self.jobs[jid] = j
        self.write(j, "issue.md", f"# {title}\n\nSimulated issue #{j['issue']}.\n")
        while j["stage"] != stage:  # fast-forward seed jobs to their stage
            self.step(j, quiet=True)
        self.save(j)

    def enter(self, j, stage):
        j["stage"] = stage
        if stage == "spec":
            self.write(j, "intake.md", f"DECISION: ACCEPT\nRISK: {j['intake']['risk']}\n\n## Summary\n- Worth building.\n- Scope: one screen.\n")
        elif stage == "build":
            j["round"] += 1
            if j["round"] == 1:
                self.write(j, "spec.md", "## Summary\n- 3 acceptance criteria.\n\n## Acceptance criteria\n- [ ] Works\n- [ ] Tested\n- [ ] Documented\n")
                j["pr"] = 100 + j["issue"]
        elif stage == "gate":
            self.write(j, "build.md", f"STATUS: READY\n\n## Summary\n- Implemented in round {j['round']}.\n")
        elif stage == "review":
            self.pending[j["id"]] = list(j["agents"]["reviewers"])
        elif stage == "approve":
            self.write(j, "decision.md", "APPROVE\n\n## Summary\n- All reviewers passed.\n")
        elif stage == "merged":
            j["ended"] = iso(now())
        j["cost_usd"] = round(j["cost_usd"] + self.rng.uniform(0.05, 0.6), 2)

    def step(self, j, quiet=False):
        jid, st, rng = j["id"], j["stage"], self.rng
        if st in ("merged", "rejected"):
            return
        if st == "needs-human":
            self.human_wait[jid] = self.human_wait.get(jid, 0) + 1
            if self.human_wait[jid] >= 4:  # a person answered
                self.human_wait.pop(jid)
                self.write(j, f"feedback-{j['round']}.md", "Ship it, but keep the old behavior behind a flag.\n")
                self.enter(j, "build")
            return
        if st == "gate":
            ok = quiet or rng.random() > 0.2
            self.write(j, f"round-{j['round']}/checks.md",
                       f"GATE: {'PASS' if ok else 'FAIL'}\n\n## Summary\n- {'All checks passed.' if ok else '2 tests failing.'}\n")
            if ok:
                return self.enter(j, "review")
            return self.enter(j, "needs-human" if j["round"] >= 3 else "build")
        if st == "review":
            todo = self.pending.get(jid, [])
            if todo:  # one reviewer reports per tick
                r = todo.pop(0)
                bad = not quiet and rng.random() < 0.15
                self.write(j, f"round-{j['round']}/review-{r}.md",
                           f"VERDICT: {'CHANGES' if bad else 'PASS'}\n\n## Summary\n- {'Needs a fix.' if bad else 'Looks good.'}\n")
                if bad:
                    self.pending[jid] = []
                    self.enter(j, "needs-human" if j["round"] >= 3 else "build")
                return
            return self.enter(j, "approve")
        self.enter(j, NEXT[st])

    def tick(self):
        with self.lock:
            live = [j for j in self.jobs.values() if j["stage"] not in ("merged", "rejected")]
            if len(live) < 6 and self.spare and self.rng.random() < 0.35:
                slug, title, risk = self.spare.pop(0)
                self.add(f"{len(self.jobs) + 1:03d}-{slug}", title, risk, "intake")
            for j in self.rng.sample(live, k=min(len(live), self.rng.randint(1, 3))):
                self.step(j)
                self.save(j)

    def run(self, interval):
        while True:
            time.sleep(interval)
            self.tick()


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8001)
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between simulated steps")
    ap.add_argument("--seed", type=int, default=None)
    a = ap.parse_args()

    root = Path(tempfile.mkdtemp(prefix="factory-sim-"))
    (root / "dashboard.html").symlink_to(HERE / "dashboard.html")  # edits show on reload
    sim = Sim(root, random.Random(a.seed))
    threading.Thread(target=sim.run, args=(a.interval,), daemon=True).start()

    handler = functools.partial(Quiet, directory=str(root))
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", a.port), handler)
    print(f"Simulating in {root}\nOpen http://localhost:{a.port}/dashboard.html  (Ctrl-C to stop)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    main()
