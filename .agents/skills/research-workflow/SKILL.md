---
name: research-workflow
description: Set up or continue a question-specific research repository, turn hypotheses into bounded tasks, and maintain reproducible evidence for mathematics, science, or ML projects. Use for sustained research workflows rather than ordinary factual questions or coursework submission.
---

# Research workflow

Use the repository as durable context. Locate `research.py`, read `project.json`,
`budget.json`, `QUESTION.md`, and `python3 research.py status`. If invoked outside a research repo,
locate the user's research template or ask for its local location; do not invent a path.
The personal master template is `https://github.com/Rafaelhajjar/research`; a request
to initialize a new question can use that template within the user's chosen destination.

## Start or clarify a question

For a new large question, create an independent project using `research.py new PATH
--question "..." --domain math|ml|science|general`. Keep unrelated questions in separate
repositories. A change of method usually belongs within the same question. If the user
already chose a structure, preserve it. See the repository's `docs/usage.md` for commands.

Establish the question, relevant prior work, assumptions, competing explanations, and
what evidence would discriminate between them. Describe novelty as provisional until
checked against primary sources. Do not silently replace a poorly defined question
with a convenient benchmark or launch speculative experiments.

## Plan and execute

Write small task specifications with concrete deliverables, dependencies, and limits.
Read the repository's `docs/evaluation.md` for the project's domain before choosing acceptance criteria.
Keep proposals distinct from the executable queue. Select tasks and enable execution
within existing session authorization; do not treat a previous project's compute
restriction as a universal rule, or permission to propose as permission to spend.

Use the bounded runner when available. Workers produce artifacts, code changes, and a
structured result. The supervisor runs the evaluator from the original project, not
the worker's edited copy. A worker must not declare itself validated. The runner's
time limit does not impose a provider billing cap. Inspect `python3 research.py budget`:
time and worker starts accumulate across sessions, and reported tokens gate later starts.
Missing usage blocks further model workers; never substitute zero or reset the ledger.
Read the repository's `docs/budget.md` for accounting and recovery. Increase limits only
within explicit user authorization. A token threshold is not a subscription-percentage
or dollar ceiling; configure provider controls separately when needed.
Do not spawn parallel agents unless explicitly requested.

## Review and continue

Inspect the actual artifacts, evaluator output, and saved code patch. Distinguish
execution failures, invalid experiments, valid negative findings, and supported claims.
Check baseline fidelity, leakage, unfair resource comparisons, uncertainty, and
alternative explanations as appropriate. Read relevant run records before proposing
the next task; do not repeat a failed route without a new reason.

Add concise findings with links to evidence and explicit limitations. For empirical
work use language such as "supports under this protocol" rather than "proves".
For formal proofs report the exact checked statement, definitions, and assumptions.
Surface changed conclusions, completion, failures requiring intervention, or a decision
the user needs to make. Respect any request for quiet routine operation.
