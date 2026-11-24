# Worker result

Write `artifacts/result.json` with these fields:

```json
{
  "summary": "What was done and observed",
  "outcome": "supports",
  "claim": "A bounded interpretation of the evidence",
  "limitations": ["What this result cannot establish"],
  "evidence": ["metrics.json", "predictions.csv"]
}
```

`outcome` is one of `supports`, `weakens`, `inconclusive`, or `not_applicable`.
This is the worker's interpretation, not a checker verdict. `evidence` contains at
least one path relative to `artifacts/`; only ordinary files within that folder are
allowed. Files must not be symlinks. Do not include secrets or private data that the
project should not retain. Large datasets and checkpoints stay outside these artifacts;
record their version, location, and hash instead.

The supervisor copies artifacts, saves a Git patch including new source files, hashes
the evidence, and runs the original project's evaluator. The evaluator command may use
`{artifacts}` and `{task}` placeholders, which are expanded as individual arguments,
without a shell. The task is an immutable per-run snapshot.

Evaluator exit 0 means the configured checks passed. Any other exit means they did not.
The supervisor reports `checks_passed`, `checks_failed`, `worker_failed`, `timed_out`,
or `interrupted`. Even `checks_passed` leaves the scientific claim `pending_review`.
Record which checks the evaluator actually performs; passing a JSON validator alone
does not validate an experiment or prove a theorem.
