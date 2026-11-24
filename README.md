# research

A reusable home for agent-assisted mathematics, science, and machine-learning research.
Create one independent repository for each large research question. Keep methods,
experiments, negative findings, and related subquestions inside that question's repo.

This repository provides the workflow; each project provides its question and evaluator.

## Start here

Requires Python 3.10+ and Git on macOS or Linux. The framework has no Python dependencies.
Codex is optional until you choose it as a worker. No model calls, paid jobs, or schedules
start when you clone this repository.

Try a complete local demonstration:

```sh
python3 research.py demo
```

It creates an isolated example under `.research/demos/`, runs a deterministic numerical
worker, checks its actual saved output, and retains the logs and evidence. It makes no
model or network calls and does not alter your research question.

Create a project for a real question:

```sh
python3 research.py new ../research-memory-transfer \
  --question "Does method X improve factual QA over baseline Y at an equal memory budget?" \
  --domain ml
```

Or use GitHub's **Use this template** button to create an independent repository and then:

```sh
python3 research.py configure --question "Your precise research question" --domain science
```

Open the question's folder in your coding agent and say:

> Use $research-workflow. Read the project, help me sharpen the question, review relevant
> prior work, and propose the smallest experiment that distinguishes the main hypotheses.

The skill travels with the repository in `.agents/skills/research-workflow/`. `AGENTS.md`
also exposes the workflow to agents that do not discover skills automatically.

## What is included

| Component | Purpose |
| --- | --- |
| `QUESTION.md` | Research question, assumptions, protocol, and decisions |
| `project.json` | Worker, evaluator, and execution limits |
| `budget.json` | Fixed project-wide time, worker-start, and model-token allowance |
| `research.py` | Project creation, task queue, bounded runner, evidence reports |
| `.agents/skills/research-workflow/` | Instructions for research agents |
| `tasks/` | Versioned task proposals and dependencies |
| `runs/` | Local artifacts, logs, code patches, and hash manifests |
| `.research/` | Local SQLite state, worktrees, demo, and project index |
| `docs/` | Usage, result contract, and domain-specific evaluation guidance |

Task specs are versioned. Local state, runs, datasets, and checkpoints are ignored by Git
to prevent accidental uploads. **Back up local evidence separately**; cloning the repository
alone does not restore it. Deliberately commit selected non-sensitive evidence when useful.

## How execution works

```text
question → task proposal → selected task → isolated worker → original evaluator → evidence → review
```

The starter runs tasks serially. It does not independently discover and pursue arbitrary
research directions. The agent skill supports planning and continuation; the runner handles
selected tasks with a finite task count and wall-clock budget. A failed check stops the batch.
The initial pilot also has a cumulative 45-minute / 3-worker-start budget and a 100,000
reported-token stop threshold. `python3 research.py budget` shows usage and remaining
allowance across sessions. The token threshold gates new turns and is not an exact
subscription-percentage cap. Read [budget details](docs/budget.md).
Execution starts disabled, and each project must supply its evaluator. Passing checks never
automatically marks a scientific claim true. No worker code is merged automatically.

Read [the operating guide](docs/usage.md), [evaluation guidance](docs/evaluation.md), and
[the result contract](docs/result-format.md). Framework tests:

```sh
python3 -m unittest discover -s tests -v
```

For future question repos, template copies provide independent histories. They do not
automatically receive framework updates; review and port updates deliberately.
