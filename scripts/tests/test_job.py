"""Unit tests for scripts/job state moves. Run: python3 -m unittest discover -s scripts/tests

No network, git or gh: every GitHub and git side effect is replaced with a stub,
and the job lives in a temporary repo with its own factory/config.json.
"""
import importlib.machinery
import importlib.util
import json
import os
import shutil
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
TEMPLATE_CONFIG = SCRIPTS.parent / "templates" / "config.json"


def load_job_module(repo, auto_merge=None):
    config = json.loads(TEMPLATE_CONFIG.read_text())
    if auto_merge is None:
        config.pop("auto_merge", None)
    else:
        config["auto_merge"] = auto_merge
    (repo / "factory").mkdir(parents=True, exist_ok=True)
    (repo / "factory" / "config.json").write_text(json.dumps(config))
    old = os.environ.get("CLAUDE_PROJECT_DIR")
    os.environ["CLAUDE_PROJECT_DIR"] = str(repo)
    try:
        loader = importlib.machinery.SourceFileLoader("factory_job", str(SCRIPTS / "job"))
        spec = importlib.util.spec_from_loader("factory_job", loader)
        mod = importlib.util.module_from_spec(spec)
        loader.exec_module(mod)
    finally:
        if old is None:
            os.environ.pop("CLAUDE_PROJECT_DIR", None)
        else:
            os.environ["CLAUDE_PROJECT_DIR"] = old
    return mod


class JobTestCase(unittest.TestCase):
    auto_merge = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="factory-job-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.job = load_job_module(self.tmp, self.auto_merge)
        self.calls = []
        j = self.job
        j.gh = lambda *a: self.calls.append(("gh",) + a) or ""
        j.gh_json = lambda *a: {"isDraft": True, "state": self.pr_state}
        j.comment = lambda kind, n, body: self.calls.append(("comment", kind, n, body))
        j.label = lambda kind, n, add=None, remove=None: self.calls.append(("label", kind, n, add, remove))
        j.run = lambda cmd, cwd=None, check=True: self.calls.append(("run",) + tuple(cmd))
        j.git = lambda job, *a, check=True: self.calls.append(("git",) + a)
        j.pr_state = lambda job: self.pr_state
        self.pr_state = "OPEN"

    def make_job(self, stage, round_=1, pr=7, risk="low"):
        d = self.job.job_dir("001-demo")
        d.mkdir(parents=True)
        (d / f"round-{round_}").mkdir()
        return {
            "id": "001-demo", "issue": 3, "title": "Demo", "issue_url": "",
            "pr": pr, "pr_url": None, "branch": "factory/001-demo",
            "worktree": str(self.tmp / ".worktrees" / "001-demo"),
            "stage": stage, "round": round_, "round_limit": 3,
            "intake": {"decision": "ACCEPT", "rescoped": False, "risk": risk, "surfaces": []},
            "agents": {"reviewers": ["code"]}, "gate": None, "reviews": {},
            "cost_usd": 0.0, "started": "2026-12-20T00:00:00Z", "ended": None,
        }

    def write(self, name, text):
        (self.job.job_dir("001-demo") / name).write_text(text)


class TransitionTable(JobTestCase):
    def test_illegal_moves_are_refused(self):
        for old, new in [("intake", "build"), ("spec", "merging"), ("build", "approve"),
                         ("review", "merging"), ("approve", "build"), ("needs-human", "approve")]:
            with self.subTest(old=old, new=new):
                job = {"id": "x", "stage": old}
                with self.assertRaises(self.job.Refused):
                    self.job.advance(job, new)

    def test_terminal_stages_never_move(self):
        for stage in ("merged", "rejected"):
            with self.subTest(stage=stage), self.assertRaises(self.job.Refused):
                self.job.advance({"id": "x", "stage": stage}, "merged")

    def test_every_listed_target_is_a_known_stage(self):
        known = set(self.job.TRANSITIONS) | self.job.TERMINAL
        for old, targets in self.job.TRANSITIONS.items():
            with self.subTest(stage=old):
                self.assertLessEqual(targets, known)


class Moves(JobTestCase):
    def test_merged_needs_a_merged_pr(self):
        job = self.make_job("review")
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "merged")
        self.pr_state = "MERGED"
        self.assertEqual(self.job.advance(job, "merged")["stage"], "merged")

    def test_approve_to_merging_needs_approve_decision(self):
        job = self.make_job("approve")
        self.write("decision.md", "ESCALATE\n\n## Why\nno\n")
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "merging")
        self.write("decision.md", "APPROVE\n\n## Why\nfine\n")
        self.assertEqual(self.job.advance(job, "merging")["stage"], "merging")

    def test_review_to_approve_refused_while_changes_wanted(self):
        job = self.make_job("review")
        self.write("round-1/review-code.md", "VERDICT: CHANGES\n\nfix it\n")
        job["reviews"] = {"code": "CHANGES"}
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "approve")

    def test_review_to_approve_when_all_pass(self):
        job = self.make_job("review")
        self.write("round-1/review-code.md", "VERDICT: PASS\n\nok\n")
        job["reviews"] = {"code": "PASS"}
        self.assertEqual(self.job.advance(job, "approve")["stage"], "approve")

    def test_review_changes_on_last_round_must_escalate(self):
        job = self.make_job("review", round_=3)
        self.write("round-3/review-code.md", "VERDICT: CHANGES\n\nfix it\n")
        job["reviews"] = {"code": "CHANGES"}
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "build")
        self.assertEqual(self.job.advance(job, "needs-human")["stage"], "needs-human")

    def test_high_risk_plan_goes_to_a_human(self):
        job = self.make_job("plan", round_=0, risk="high")
        self.write("plan.md", "PLAN: READY\n\nsteps\n")
        self.write("plan-review.md", "VERDICT: PASS\n\nok\n")
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "build")
        self.assertEqual(self.job.advance(job, "needs-human")["stage"], "needs-human")

    def test_needs_human_back_to_build_needs_fresh_feedback(self):
        job = self.make_job("needs-human")
        self.write("decision.md", "ESCALATE\n\n## Why\nlook\n")
        with self.assertRaises(self.job.Refused):
            self.job.advance(job, "build")


class ApprovedHandOff(JobTestCase):
    """With auto_merge unset, an approved job waits for a person, never gh pr merge."""

    def test_auto_merge_defaults_off(self):
        self.assertFalse(self.job.AUTO_MERGE)

    def test_approved_needs_human_says_ready_to_merge(self):
        job = self.make_job("merging")
        self.write("decision.md", "APPROVE\n\n## Summary\n- fine\n")
        self.assertEqual(self.job.advance(job, "needs-human")["stage"], "needs-human")
        comments = [c for c in self.calls if c[0] == "comment"]
        self.assertEqual(len(comments), 1)
        self.assertIn("approved, ready for you to merge", comments[0][3])
        self.assertFalse(any(c[:3] == ("gh", "pr", "merge") for c in self.calls))

    def test_cmd_merge_hands_off_without_merging(self):
        job = self.make_job("approve")
        self.write("decision.md", "APPROVE\n\n## Summary\n- fine\n")
        self.job.sync = lambda j: j
        real_run = self.job.subprocess.run
        self.addCleanup(setattr, self.job.subprocess, "run", real_run)
        self.job.subprocess.run = lambda *a, **k: type("R", (), {"returncode": 0, "stdout": "PASS"})()
        self.job.git = lambda job, *a, check=True: type("R", (), {"returncode": 0, "stdout": ""})()
        self.job.cmd_merge(job)
        saved = json.loads((self.job.job_dir("001-demo") / "job.json").read_text())
        self.assertEqual(saved["stage"], "needs-human")
        self.assertFalse(any(c[:3] == ("gh", "pr", "merge") for c in self.calls))


class AutoMergeOn(JobTestCase):
    auto_merge = True

    def test_flag_is_read(self):
        self.assertTrue(self.job.AUTO_MERGE)


if __name__ == "__main__":
    unittest.main()
