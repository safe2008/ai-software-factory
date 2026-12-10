# ai-software-factory

Claude Code plugin `factory`: an orchestrator skill drives GitHub issues labeled
`factory` through intake → spec → plan → build → gate → review → approve, using
specialised subagents, deterministic scripts as the only state-writers, and hooks
as guardrails.

## Install

From GitHub:

```
/plugin marketplace add safe2008/ai-software-factory
/plugin install factory@ai-software-factory
```

From a local clone (for developing the plugin):

```
/plugin marketplace add /path/to/ai-software-factory
/plugin install factory@ai-software-factory --scope project
```

Restart Claude Code after installing.

Note: another public repo also uses the marketplace name `ai-software-factory`
(`patchy631/ai-software-factory`). If you added it earlier, remove it first with
`/plugin marketplace remove ai-software-factory`.

## Set up a repo

In the repo you want the factory to work on:

```
/factory-init
```

This creates `factory/config.json`, a `factory/checks.sh` stub, `factory/evals/`
and gitignore entries. Edit `checks.sh` so it runs your build, lint and tests,
and fill in the `project_profile` block in `config.json`.

## Use

```
/factory run          drain the queue of open `factory` issues
/factory run <n>      run one issue now
/factory <anything>   ask about jobs, give feedback, file a feature
```

## Layout

- `.claude-plugin/`: plugin and marketplace manifests
- `agents/`, `skills/factory/`, `commands/`: subagents, orchestrator skill, `/factory-init`
- `hooks/`: guardrail hooks (`hooks.json`)
- `scripts/`: state scripts (`job`, `route`, `gate`, `retro`, `eval`, `factory-init`)
- `templates/`: files `/factory-init` copies into a project
- `factory/`: this repo's own runtime state and test config (not part of the plugin)
- `factory/dashboard/`: live board (Python backend + static frontend); see `factory/deploy/k8s/README.md` for Docker and Kubernetes

Based on [zazencodes software-factory-claude-code-v2](https://github.com/zazencodes/zazencodes-season-3/tree/main/src/software-factory-claude-code-v2).
