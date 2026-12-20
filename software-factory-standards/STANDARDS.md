# AI Software Factory standards

Version: 2026-12-20. Source of truth: the AI Software Factory standards Claude Doc.

## Purpose and source

Every change the factory ships is a draft pull request that carries its own proof, built by a fixed team of Claude Code agents from one approved issue contract, and merged only by a human.

These standards turn Chase’s article [Opus 5.5 + GitHub: Build Your Own Multi-Agent Development Team](https://x.com/0xChaseTM/status/2109980695787454803) (13 Oct 2026) into rules for the AI Software Factory for Claude Code.

**How to read the labels**

- **\[Post\]** comes straight from the article. These are the core standards.
- **\[Added\]** fills a gap the article leaves open. These are optional; adopt them per repository.

**Scope:** any repository the factory works on, new (the AI-native SDLC starter) or legacy. **Key words:** MUST is required, SHOULD is the default unless a reason is recorded, MAY is optional.

## Core principles

Eight principles decide every rule below; when a case is not covered, follow the principle.

1. **Baseline before change. \[Post\]** No agent edits code until the repo’s setup, build and tests have been run and their results recorded.
2. **Contract before code. \[Post\]** Every issue gets a written, human-approved contract: acceptance criteria, shared interfaces, file ownership, dependencies and required evidence.
3. **One owner per file. \[Post\]** Each worker edits only the files the contract assigns it. Shared contracts change only through the Architect.
4. **Isolate, then integrate. \[Post\]** Parallel work happens in separate Git worktrees; changes meet only at integration.
5. **Evidence, not claims. \[Post\]** “Done” means commands, exit codes and a reviewed commit SHA, not a worker saying it succeeded.
6. **Approval belongs to a commit. \[Post\]** Any code change after verification starts a new verification cycle.
7. **Humans merge. \[Post\]** The factory delivers a draft PR. A person decides when it is ready and merges it.
8. **Measure before scaling. \[Post\]** Start with one small issue and add parallelism only where the metrics show it helps.

## Roles: agents and humans

Six agent roles do the engineering and one human approves the contract and merges; the Architect is the main Claude Code session and the other five are subagents defined in `.claude/agents/`. \[Post\]

| Role | Does | Tools | Workspace | Hands back |
| --- | --- | --- | --- | --- |
| Architect | Writes the contract, assigns work, settles API questions, routes defects | Agent, Read, Grep, Glob, Write, Edit, Bash | Integration checkout | Approved contract, assignments |
| Backend Engineer | Implements assigned backend changes | Read, Grep, Glob, Write, Edit, Bash | Own worktree | Handoff record, commit SHA |
| Frontend Engineer | Implements assigned interface changes against the contract | Read, Grep, Glob, Write, Edit, Bash | Own worktree | Handoff record, commit SHA |
| Test Engineer | Writes acceptance tests; runs all checks on the candidate SHA; never edits source while verifying | Read, Grep, Glob, Write, Edit, Bash | Own worktree | Commands, exit codes, output, blockers |
| Code Reviewer | Reviews the integrated code and test evidence for correctness, regressions, security and missing criteria | Read, Grep, Glob only | Read-only | PASS or CHANGES\_REQUESTED with the reviewed SHA |
| Release Engineer | Integrates worker commits in order; prepares the draft PR | Read, Grep, Glob, Write, Edit, Bash | Integration branch | Integrated SHA, PR body |
| Human owner | Approves the contract, reviews the draft PR, merges | n/a | n/a | Merge decision |

**Role rules \[Post\]**

- Agent definitions MUST use YAML frontmatter with `name`, `description`, `tools` and `model: inherit`, then Markdown instructions.
- Workers MUST stay inside their assignment and return ambiguities to the Architect instead of changing shared contracts.
- The Code Reviewer MUST NOT run or change code; it judges the code and the Test Engineer’s evidence.
- Agents MUST NOT merge, and MUST NOT push or open a PR until verification passes.

**Optional \[Added\]**

- Add a Security Reviewer (read-only) for repos that handle auth, payments or personal data.
- Add a Docs or Migration Engineer when an issue needs them; give each its own file ownership in the contract.

## Required workflow

Every issue runs the same seven stages, and no stage starts until the previous stage’s exit condition is met. \[Post\]

1. **Preflight.** Read the README, manifests and tests; run the documented setup and baseline checks without fixing anything. Exit: branch, starting SHA, stack, commands with exit codes, and known failures are recorded.
2. **Contract.** The Architect reads the GitHub issue and writes `docs/work-items/issue-<number>.md`: acceptance criteria, shared API or data contracts, file ownership per worker, dependencies, required checks and handoff evidence. Missing requirements and overlapping ownership are flagged. Exit: a human approves it and it is committed with the agent configuration.
3. **Isolate.** Backend, Frontend and Test Engineers run with `isolation: worktree`, and `worktree.baseRef` is `head` so worktrees include the committed contract. Exit: integration checkout clean, batch starting SHA recorded.
4. **Build.** Independent work runs in parallel; dependent work runs in order. Each worker verifies its starting SHA first, installs dependencies in its own worktree, edits only owned files, commits, and returns the handoff record. Exit: every worker has a committed handoff.
5. **Integrate.** The Release Engineer checks ownership, contract changes and unexpected files, then applies commits in dependency order. On conflict it aborts and reports to the Architect; it never guesses which version wins. Exit: one integrated candidate SHA.
6. **Verify.** The Test Engineer runs build, lint, type checks and tests on the candidate SHA and exercises the acceptance criteria against the real backend. The Code Reviewer then returns PASS or CHANGES\_REQUESTED. Defects go back to their owner and through integration again, with a new candidate SHA. Exit: all required checks pass and review is PASS on the same SHA.
7. **Deliver.** The Release Engineer confirms clean tree, HEAD equals the verified SHA, PASS verdict, correct repo and base branch, and no existing PR, then opens or updates a draft PR. Exit: GitHub shows `isDraft: true` and `headRefOid` equals the verified SHA; CI results are reported separately from local checks.

**Worker handoff record \[Post\]** (every worker returns all fields):

```
Role:
Worktree path:
Branch:
Starting SHA:
Commit SHA(s), in application order:
Changed files:
Checks run and exit codes:
Unresolved blockers:
```

**Draft PR body \[Post\]** is written to `.git/agent-pr.md`, outside tracked files: issue reference and problem, summary of changes, acceptance criteria with results, exact verified SHA, test commands with exit codes, known limitations, and notes for the human reviewer.

**Optional \[Added\]**

- Use a Definition of Ready for issues: an issue without testable acceptance criteria is not given to the factory.
- Label issues `factory:ready`, `factory:in-progress`, `factory:needs-human` so the board shows where each one stands.

## Repository conventions

Every factory repo carries the same files in the same places, so any agent or person can find the team, the contract and the evidence. \[Post unless marked\]

| Path | Holds | Rule |
| --- | --- | --- |
| `CLAUDE.md` | Repo map, setup and check commands, completion rules | Built from preflight findings; kept current |
| `.claude/agents/*.md` | The six role definitions | One file per role; frontmatter as in Roles |
| `.claude/settings.json` | `worktree.baseRef: head`; experimental Agent Teams off | Merge changes; preserve existing settings |
| `.gitignore` | `.claude/worktrees/` | Worktrees never committed |
| `docs/work-items/issue-<n>.md` | The approved issue contract | Committed before any worker starts |
| `docs/agent-workflow.md` | The unattended-run runbook | Required before automation |
| `.github/workflows/ai-team.yml` | Manual-trigger GitHub Actions workflow | Lands through normal review |
| `.git/agent-pr.md` | Draft PR body | Never tracked |
| `docs/factory-metrics.md` \[Added\] | Per-issue run log (see Metrics) | Optional |

**Branches \[Post\]**

- Integration branch per issue: `ai-team/issue-<number>`. Workers use their own worktree branches.
- The integration branch stays unchanged while a parallel batch runs, so all workers share one starting commit.
- Nothing is merged into the default branch by an agent.

**Optional \[Added\]**

- Protect the default branch: require a human approval and green CI before merge.
- Add `CODEOWNERS` so the human reviewer for each area is requested automatically.
- Use Conventional Commits in worker commits so the PR summary can be generated from history.

## Quality and security gates

A change passes only when every gate below holds for the same commit SHA; a failing, blocked or unverified check stops delivery.

**Quality gates \[Post\]**

- Required build, lint, type and test commands all exit 0 on the candidate SHA.
- Every acceptance criterion in the contract is exercised, not just covered by unit tests.
- Real frontend and backend are tested together; a pass against mocks does not count.
- New requirements have their own tests; a green existing suite is not enough.
- Tests are never weakened, skipped or deleted to make an implementation pass.
- Code review is PASS and names the reviewed SHA.
- If tests cannot run, the gate is blocked, not passed.

**False-confidence checks \[Post\]**

| Signal | What still needs checking |
| --- | --- |
| Frontend passes with mocks | Compatibility with the real backend |
| Unit tests pass | The complete user flow |
| Existing suite stays green | Coverage of the new requirements |
| Tests cannot run | Missing prerequisites; verification stays blocked |

**Security gates \[Post\]**

- Code Reviewer checks every change for security problems.
- Reviewer agent is read-only; each role gets only the tools it needs.
- In CI, the API key lives in a repository secret (`ANTHROPIC_API_KEY`) and checkout uses `persist-credentials: false`.
- Workflow permissions are limited to contents, pull-requests, issues and id-token.

**Automation limits \[Post\]**

| Control | Limit | Purpose |
| --- | --- | --- |
| Runner timeout | 30 minutes | Bounds runner time |
| Coordinator turns | 80 | Limits the Architect’s run |
| API budget | USD 10 per run (estimate) | Stops at the client’s spending estimate; can overshoot |
| Repair cycles | 2, then report blockers | Prevents endless correction loops |
| Concurrency | 1 active workflow | Serializes repository writes |

Automation starts only after one issue has gone through the full cycle by hand, uses a manual `workflow_dispatch` trigger with an issue number, stops if the approved contract is missing, saves checkpoints and worker branches remotely, resumes without duplicating a PR, and never merges. Test recovery on purpose by interrupting a small run and rerunning it.

**Optional \[Added\]**

- Run secret scanning and dependency audit (for example `gitleaks`, `npm audit` or `pip-audit`) as required checks.
- Add SAST (for example CodeQL) on every draft PR.
- Deny agents network access and package installs outside the documented setup.
- Block changes to `.github/workflows/` and `.claude/` from inside a factory run; they change only through human review.

## Metrics and adoption

Every run records four numbers, and parallelism grows only when they show another agent helps. \[Post\]

| Metric | What to record |
| --- | --- |
| Elapsed time | Issue start to verified draft PR |
| API cost | Estimated spend for the run, subagents included |
| Repair cycles | Verify-fail-fix loops before PASS |
| Human interventions | Times a person had to step in outside contract approval and merge |

&#91;Added, optional\] Also track first-pass review rate (PASS with no repair) and how many draft PRs merge without rework.

**Adoption checklist** (one repo, one small issue first) \[Post\]

- [ ] Install Git, GitHub CLI, the project runtime and Claude Code; authenticate `gh`
- [ ] Run preflight and record the baseline
- [ ] Create the six agent definitions and `CLAUDE.md`; keep experimental Agent Teams off
- [ ] Set worktree isolation and `worktree.baseRef: head`; ignore `.claude/worktrees/`
- [ ] Write and approve the first issue contract; commit it with the configuration
- [ ] Run build, integrate, verify and deliver by hand on one issue with clear acceptance criteria
- [ ] Record the four metrics
- [ ] Write `docs/agent-workflow.md` and add `.github/workflows/ai-team.yml` through normal review
- [ ] Test recovery by interrupting and rerunning a small automated run
- [ ] &#91;Added\] Apply these standards to the AI-native SDLC starter repo and the legacy example repo

## Source

- Chase (@0xChaseTM), [Opus 5.5 + GitHub: Build Your Own Multi-Agent Development Team (Full Course)](https://x.com/0xChaseTM/status/2109980695787454803), X article, 13 Oct 2026. Read in full on 20 Dec 2026. Images in the article were not transcribed.
