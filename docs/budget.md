# Fixed pilot budget

`budget.json` is the versioned resource contract. The initial harmful-replay pilot uses:

| Limit | Initial value | What the runner does |
| --- | --- | --- |
| Project execution time | 2,700 seconds / 45 minutes | Persists cumulative worker/evaluator elapsed time and limits each new task to the remaining allowance |
| Worker invocations | 3 total, including failed starts and retries | Refuses a fourth start, even in another runner session |
| Per-task execution time | 900 seconds / 15 minutes in project.json | Stops the subprocess group when its allowance expires |
| Reported model tokens | 100,000 input + output tokens | Blocks subsequent workers after the reported total reaches the threshold |
| Artifact storage | 100 MiB per task in project.json | Refuses oversized worker artifacts |
| Hardware and spending | CPU only; no cloud compute or paid API fallback | A policy for workers; default Codex launch also requires ChatGPT login and removes API-key environment variables |

The 100,000-token threshold is a conservative starting guardrail, not an estimate of
subscription percentage. You can change the versioned contract when the user authorizes
a different budget. It is not permission to run an experiment; execution still starts
disabled. Framework tests and the no-model demo use separate temporary/example projects.

## Inspect usage

```sh
python3 research.py budget
python3 research.py status
python3 research.py report
```

The SQLite ledger in `.research/state.sqlite` retains starts and usage across sessions.
Workers receive `RESEARCH_SUPERVISOR_ROOT`: their CLI status, budget, and report reads
use the supervisor's ledger instead of an empty worktree-local database. The worker CLI
cannot start nested workers, manage the queue, or reconcile usage. In-progress runs are
shown separately because their final token total has not arrived yet.
A task first reserves its available time, then settles the reservation using measured
elapsed time. An abruptly interrupted supervisor leaves its full reservation charged;
`recover` never refunds it automatically. A normal failed or timed-out run still counts
as a worker invocation. There is no budget-reset command. Increasing a CLI session limit
does not increase the project's allowance.

Keep the ledger when moving the project. If run evidence exists but the database is
missing, the runner refuses to silently restart the allowance. This is a local guardrail,
not a cross-machine billing service: separate fresh clones have separate ledgers. Run one
canonical checkout per question, and migrate both `runs/` and `.research/`. Deleting both
the ledger and evidence, editing the program, or launching commands directly can bypass
local accounting. A shared remote service would be needed for distributed enforcement.

## Subscription accounting is not an exact billing cap

The default worker uses `codex exec --json`. The supervisor reads `turn.completed`
usage events from stdout. It sums input and output tokens; cached input and reasoning
counts are breakdowns and are not added again. Worker-reported artifact metrics are not
used to decide the token total.

Token reporting arrives after a turn. One turn can exceed the remaining threshold;
the runner then blocks another start. Time and invocation limits remain independently
enforced. A token threshold is not an exact dollar, credit, or subscription-percentage
ceiling. This project does not configure account-level billing or prevent other chats
from using the same subscription. It does not meter model calls hidden in evaluators,
tools, detached jobs, or separately launched agents; those are outside the pilot policy.

If a model worker fails, times out, or omits a usable final usage event, its usage stays
unknown and further workers are blocked while a token threshold is enabled. Inspect the
saved logs/provider evidence, then explicitly reconcile the total:

```sh
python3 research.py budget reconcile RUN_ID \
  --reported-tokens 12345 --reason "Verified this run's saved provider usage"
```

Reconciliation cannot reduce tokens already observed, erase an invocation, or refund
execution time. Its reason and previous values are saved in the run evidence. Never
enter zero just because telemetry is unavailable. Workers that genuinely make no model
calls, such as the demo, use `worker_usage_mode: "none"`; Codex requires `codex_json`.

GPU/cloud restrictions are policy, not a hardware/network security boundary. Runtime
cleanup adds a little overhead; detached/external jobs need independent scheduler limits.
For stronger isolation use a CPU-only container/host and keep cloud credentials out of
the worker environment. An arbitrary custom worker command remains trusted configuration.

Official sources: [Codex JSON events](https://learn.chatgpt.com/docs/non-interactive-mode)
and [subscription usage](https://learn.chatgpt.com/docs/pricing). OpenAI documents variable
subscription consumption, so this framework does not convert tokens into a claimed plan
percentage or use API prices to price included subscription usage.
