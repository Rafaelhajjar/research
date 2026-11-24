# Working in this research project

Read `project.json`, `QUESTION.md`, and `.agents/skills/research-workflow/SKILL.md` first.
Use `python3 research.py status` to recover task and run state. Chat history is not the
research record. Read source artifacts before making claims about completed work.

Keep the question, candidate methods, observations, and interpretations distinct.
Define the question and a meaningful evaluator before launching experiments. A valid
negative result is useful evidence. A successful process exit does not establish a claim.

Task proposals live in `tasks/`; run evidence lives in `runs/`; `.research/` holds local
queue state and isolated Git worktrees. Keep large data and checkpoints outside Git.
Record source URLs, versions, data splits, seeds, commands, baseline commits, and limits
when relevant. Do not invent results or describe a numerical check as a formal proof.

Execution must fit the user's current authorization and `project.json`. Permission for
an authorized batch persists: do not repeatedly request it for each routine task. Proposed
tasks are not automatically executable; `task ready` selects tasks for the runner. Do not
change the evaluator, execution policy, or research target to make a worker result pass.
Do not publish, send messages, launch paid compute, or access new private sources unless
the session authorizes it. Preserve other running processes.

Workers operate in isolated worktrees. Write outputs to `artifacts/` and return
`artifacts/result.json` using `docs/result-format.md`. Never mark your own task checked.
Do not create extra agents unless the user asks for parallel work. A separate supervisor
runs the configured evaluator and saves its verdict; substantive scientific conclusions
remain subject to evidence review.

Run `python3 -m unittest discover -s tests -v` after changing the framework. To run its
local demonstration without a model or network, use `python3 research.py demo`.
