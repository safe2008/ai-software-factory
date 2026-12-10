---
description: Scaffold the current repo for the factory plugin (config, checks, state dirs).
---

Set up the current repository to run the factory plugin.

1. Run the initialiser:

   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/factory-init"`

2. Show the user what it created or kept.

3. Open `factory/config.json` and help the user fill in `project_profile`:
   - `description`: what this project is and what work belongs in it (intake reads this).
   - `security_hot_spots`: the areas most dangerous in this project (reviewer-security reads this).
   - `always_escalate`: change types a human must always approve (approver reads this).
   - `user_context`: who the users are and how roles/permissions divide them (reviewer-ux reads this).

   Also adjust `base_branch`, `concurrency`, `max_rounds` and `routing` if the defaults do not fit.

4. Open `factory/checks.sh` and replace the stub with this project's real build,
   lint, typecheck and test commands. The gate runs this in each job's worktree;
   a non-zero exit fails the gate.

5. Remind the user: the engine (agents, skill, scripts, hooks) lives in the
   plugin. Only per-project state and config live in this repo, and `factory/jobs/`,
   `factory/loop/` and the retro outputs are gitignored runtime state.
