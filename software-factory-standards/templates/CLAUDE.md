# CLAUDE.md

This repository runs the AI Software Factory. Fill in the TODOs from the
preflight report (docs/baseline.md) before the first issue.

## Repository map
- TODO: main entry points, packages, where tests live

## Commands
The factory reads these from `.claude/factory.env`; keep both in sync.
- Setup: TODO
- Build: TODO
- Lint: TODO
- Type check: TODO
- Test: TODO

## Team
Architect (main session) plus backend-engineer, frontend-engineer, test-engineer,
code-reviewer, release-engineer. Definitions live in `.claude/agents/`.

## Completion rules
- No implementation without an approved contract in `docs/work-items/issue-<n>.md`.
- Workers edit only owned files and return the handoff record (`docs/templates/handoff.md`).
- "Done" = `scripts/factory/check-gates.sh <sha>` passes AND code review is PASS on the same SHA.
- Any code change after verification starts a new verification cycle.
- Never weaken tests. Never merge. Delivery is a draft PR.
