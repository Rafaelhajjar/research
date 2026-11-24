# Operating guide

## 1. Create and define a question

Run `research.py new` from your template to create a separate directory and initialize
an independent Git repository. It copies the framework and documents, never another
project's tasks, runs, secrets, data, or queue state. Local copies appear in the template's
`python3 research.py projects` index; the index contains local paths and is not uploaded.

For an already generated GitHub template copy, run `research.py configure`. Fill in
QUESTION.md with the target, prior work, hypotheses, evaluator, budget, and stopping rules.
Choose `math`, `ml`, `science`, or `general`; the domain is guidance, not an automatic checker.

To create a GitHub copy of the master template:

```sh
gh repo create research-your-question --template Rafaelhajjar/research --private --clone
```

Independent question repositories are template copies rather than GitHub forks. Each
starts its own project history. Keep the master focused on reusable infrastructure.

## 2. Propose and select tasks

```sh
python3 research.py task add --title "Reproduce the baseline" \
  --instructions "Reproduce the frozen validation protocol; save predictions, metrics, environment versions, and limitations." \
  --kind experiment --timeout 900
```

The command prints a task id. `task add` creates a proposal. Use the returned id below:

```sh
python3 research.py task ready t-012345abcdef
python3 research.py status
```

Select tasks only within the user's authorization. A user can authorize an entire bounded
batch; no repeated approval is needed for each selected task. `--depends-on` accepts
existing task ids; dependent tasks become eligible when their prerequisites pass checks.
Editing a task resets its selection so a changed experiment is not silently executed.

## 3. Configure actual execution

Read [the fixed project budget](budget.md) and inspect `python3 research.py budget`.
In project.json, set `execution.evaluator_command` to a substantive checker, for example:

```json
["python3", "evaluators/check_validation.py", "{artifacts}", "{task}"]
```

That file is project-specific and must be implemented. Do not substitute the demo checker.
Commands are argument arrays, not shell strings. The evaluator runs from the original
project and receives a snapshot of the task plus copied worker outputs. Its process has
ordinary local permissions; use stronger isolation for untrusted workers or sensitive data.

The default worker uses `codex exec --json --sandbox workspace-write -` and requires Codex
signed in with ChatGPT for this subscription pilot. API-key environment variables are
removed from the worker environment; no API-key fallback is selected. You may substitute any executable that accepts
the task prompt on stdin and writes the required artifacts in its current directory.
An interactive agent can also maintain the repository without using the runner; its
usage is outside this runner's ledger. Set `worker_usage_mode` to `codex_json` for a
Codex JSON event stream, or `none` only for workers that make no model calls.

Within the agreed scope, set `execution.enabled` to true. Check the time and artifact
limits. Commit the configuration, evaluator, task specs, and code before a run:

```sh
git add .
git commit -m "Define question, evaluator, and first task"
python3 research.py run --max-tasks 1 --max-seconds 900
```

The runner requires a clean working tree and creates a branch/worktree from the recorded
commit for every task. It saves structured evidence, stdout/stderr, a source-code patch,
and SHA-256 hashes. It never merges worker changes into the original project.

Maximum session time and per-task time include the worker and evaluator subprocesses.
Brief setup, shutdown, and evidence copying add overhead. Timeout cleanup targets that
subprocess group only. Detached processes and external cluster/cloud jobs need their own
scheduler limits. This is not a provider token or dollar cap; enforce billing limits at
the provider and compute platform. A separate persistent project allowance limits starts
and cumulative elapsed time even if larger session arguments are supplied. Token usage
is recorded after turns and gates subsequent starts. The runner does not install a recurring automation.

## 4. Inspect evidence and choose the next step

```sh
python3 research.py status
python3 research.py report > REPORT.md
```

Read `runs/<run-id>/record.json`, `manifest.json`, evaluator logs, and the saved artifacts.
Run records distinguish evaluator failures, worker failures, timeouts, and passed checks.
The worker's positive/negative interpretation is separate from the evaluator's verdict.
Make a findings note with evidence links after reviewing the claim and alternatives.

Worker edits remain in the worktree shown by `status`. Inspect them with `git -C PATH diff
HEAD`; review `code.patch` before deliberately applying or committing relevant changes.
Do not blindly import changed evaluators, instructions, or execution policy. Review
whether the result suggests a new experiment, a smaller missing step, or stopping a route.

Tasks that fail become `needs_attention`. After diagnosis, explicitly select one again
with `task ready`; there is no automatic infinite retry loop. One runner per question is
supported. Independent question repositories can run independently with separate budgets.

## 5. Interrupted runs and retention

Normal Ctrl-C terminates the active subprocess group, records interruption, and stops.
If the supervisor is killed abruptly, inspect the worktree and recorded process first.
`python3 research.py recover RUN_ID` marks a stale run interrupted only on its original
host and only if its recorded process is no longer present. It never kills a process or
automatically relaunches an experiment. Then select the task again if appropriate.

Worktrees and run evidence persist for inspection. Back up `runs/` and `.research/` with
the project when migrating machines; Git alone does not contain them. SQLite holds local
selection and execution state. On a fresh clone, task files reappear as proposals, never
silently as authorized jobs. Keep large data/checkpoints in versioned external storage
and save hashes/locations in the result artifacts. Prune worktrees only after preserving
their code changes and evidence.

## Learning by building

Use this order: run the local demo; inspect its actual artifacts; make its checker fail;
create a real question; reproduce one baseline; implement a project evaluator; select and
run one task; inspect the report; then authorize a larger batch. Add parallel workers,
remote compute, or automatic task planning only when the single-worker loop is useful.
