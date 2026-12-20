# AI Software Factory - setup scripts

Bash scripts that scaffold a git repository to the **AI Software Factory standards**
(Architect + five helper agents, approved issue contracts, worktree isolation,
evidence-based gates, draft-PR delivery, run metrics).

Based on Chase's article "Opus 5.5 + GitHub: Build Your Own Multi-Agent Development Team" (X, 13 Oct 2026).

## What is in the box

```
setup-factory.sh                 # installer: run once per repo, safe to rerun
templates/                       # everything it copies into your repo
  CLAUDE.md                      # repo map, commands, completion rules (fill in TODOs)
  .claude/agents/                # architect, backend-engineer, frontend-engineer,
                                 # test-engineer, code-reviewer (read-only), release-engineer
  .claude/factory.env            # your setup/build/lint/typecheck/test commands
  docs/work-items/TEMPLATE.md    # issue contract template
  docs/templates/handoff.md      # worker hand-back record
  docs/templates/pr-body.md      # draft PR body (written to .git/agent-pr.md, never committed)
  docs/agent-workflow.md         # 7-stage runbook for manual and unattended runs
  docs/factory-metrics.md        # run log: time, cost, repair cycles, interventions
  .github/workflows/ai-team.yml  # manual-trigger workflow with the run limits
  scripts/factory/
    preflight.sh                 # stage 1: record baseline -> docs/baseline.md
    new-contract.sh <n>          # stage 2: create docs/work-items/issue-<n>.md
    check-gates.sh [sha]         # stage 6: clean tree, HEAD == sha, all checks exit 0
    deliver-check.sh <pr> <sha>  # stage 7: draft PR exists and points at the verified sha
    log-metrics.sh ...           # append one run to docs/factory-metrics.md
```

The installer also merges `"worktree": {"baseRef": "head"}` into
`.claude/settings.json` (keeping your other settings) and adds `.claude/worktrees/`
to `.gitignore`.

## Quick start

```bash
# 1. Preview what would change (writes nothing)
bash setup-factory.sh --repo /path/to/your-repo --dry-run

# 2. Apply
bash setup-factory.sh --repo /path/to/your-repo

# 3. Configure and record the baseline
cd /path/to/your-repo
$EDITOR .claude/factory.env CLAUDE.md
scripts/factory/preflight.sh

# 4. First issue
git switch -c ai-team/issue-123
scripts/factory/new-contract.sh 123        # reads the issue with gh if logged in; --no-gh for placeholders
$EDITOR docs/work-items/issue-123.md       # fill in, then a human sets Status: APPROVED
git add -A && git diff --cached && git commit -m "Configure AI Software Factory"

# 5. Run the team
claude --agent architect --model claude-opus-5-5 --effort medium

# 6. Gates and delivery
scripts/factory/check-gates.sh <candidate-sha>
scripts/factory/deliver-check.sh <pr-number> <verified-sha>
scripts/factory/log-metrics.sh 123 42 3.50 1 0 no "first run"
```

## Installer options

| Option | Effect |
| --- | --- |
| `--repo PATH` | Target repository (default: current directory) |
| `--dry-run`, `-n` | Show every action, write nothing |
| `--force` | Replace template files that differ; old file kept as `<file>.bak-<timestamp>` |
| `--skip-workflow` | Do not add `.github/workflows/ai-team.yml` |
| `-h`, `--help` | Show usage |

## Safety

- **Idempotent.** A rerun reports `same` for files already in place and changes nothing.
- **Your files win.** A file that differs from the template is kept unless you pass `--force`.
  `CLAUDE.md`, `.claude/factory.env` and `docs/factory-metrics.md` hold your data and are
  never replaced, even with `--force`.
- **Backups.** Every replace or settings merge keeps a `.bak-<timestamp>` copy. Delete them
  once you've checked the result; they are not gitignored.
- **No side effects.** The scripts never commit, push, install software or change GitHub.
  Only `new-contract.sh` (reads an issue) and `deliver-check.sh` (reads a PR) call `gh`,
  and both only read.
- **No secrets.** Nothing here holds a key. The workflow reads `ANTHROPIC_API_KEY` from
  a repository secret, which you add yourself (or run `/install-github-app` in Claude Code).

## Gate exit codes (`check-gates.sh`)

| Code | Meaning |
| --- | --- |
| 0 | All configured gates passed on the candidate SHA |
| 1 | A gate failed, or the checks changed the working tree |
| 3 | Blocked: dirty tree, HEAD is not the candidate, unknown SHA, or no `TEST_CMD` |

Evidence is written to `.git/factory-evidence-<sha>.md` (inside `.git`, so it never dirties
the tree). Acceptance criteria and code review stay with the Test Engineer and Code Reviewer;
the script reminds you of them but cannot judge them.

## Workflow limits (`ai-team.yml`)

30-minute runner timeout, 80 coordinator turns, about USD 10 estimated API budget per run,
2 repair cycles, one active run at a time, manual trigger only, never merges. The workflow
also refuses to start unless the issue contract says `Status: APPROVED`.

Check before first use: add your runtime setup where the TODO says, and confirm the
`actions/checkout` and `anthropics/claude-code-action` versions match what your org allows.

## Requirements

bash 4+, git. Optional: jq (settings merge and gh output), gh (contracts and delivery check),
Claude Code CLI. The installer checks for these but installs nothing.
