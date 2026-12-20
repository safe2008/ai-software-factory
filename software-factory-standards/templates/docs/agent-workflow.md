# Agent workflow (unattended runs)

The Architect follows this runbook for every issue, by hand or from
`.github/workflows/ai-team.yml`. Automate only after one issue has completed the
full cycle by hand.

## Preconditions
- `docs/work-items/issue-<number>.md` exists, is committed, and says `Status: APPROVED`.
- Stop and report if requirements are missing or ambiguous.

## Stages
1. **Preflight** - `scripts/factory/preflight.sh` (once per repo, and when setup changes).
2. **Contract** - approved and committed (precondition above).
3. **Isolate** - integration branch `ai-team/issue-<number>`; record starting SHA; tree clean.
4. **Build** - delegate to backend-engineer, frontend-engineer, test-engineer in worktrees.
   Each verifies its starting SHA, edits only owned files, commits, returns the handoff record.
5. **Integrate** - release-engineer applies worker commits in dependency order.
   Conflicts are aborted and reported, never guessed.
6. **Verify** - test-engineer runs `scripts/factory/check-gates.sh <sha>`; code-reviewer returns
   PASS or CHANGES_REQUESTED for the same SHA. Defects go back to their owner. At most
   2 repair cycles, then report blockers.
7. **Deliver** - release-engineer writes `.git/agent-pr.md`; create or update ONE draft PR;
   `scripts/factory/deliver-check.sh <pr-or-branch> <sha>` confirms isDraft and headRefOid.

## Checkpoints
Persist after each stage, remotely, separate from verified code (for example as a
comment on the issue, or a `checkpoint/issue-<number>` branch):
- Starting SHA and worker branches
- Completed worker commits
- Integration status
- Verification SHA, results and review verdict
- Existing draft PR, if any

## Reruns
Inspect existing branches, checkpoints and PRs first. Resume incomplete work.
Never create a duplicate PR. Re-verify whenever the implementation changes.

## Never
- Merge automatically
- Weaken, skip or delete tests
- Edit `.github/workflows/` or `.claude/` from inside a run
- Proceed while a required check is failing, blocked or unverified
