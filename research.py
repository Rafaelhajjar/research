#!/usr/bin/env python3
"""A standard-library research template and bounded, serial task runner (Python 3.10+)."""
from __future__ import annotations

import argparse
import contextlib
import datetime as dt
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import time
import uuid

VERSION = "1.0.0"
COPY_PATHS = ["research.py", "project.json", "QUESTION.md", "AGENTS.md", "CLAUDE.md",
              ".gitignore", ".agents", ".github", "docs", "evaluators", "examples", "tests"]
OUTCOMES = {"supports", "weakens", "inconclusive", "not_applicable"}


def now():
    return dt.datetime.now(dt.timezone.utc).isoformat()


def write_json(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    temp.write_text(json.dumps(obj, indent=2) + "\n")
    temp.replace(path)


def load_json(path):
    return json.loads(path.read_text())


def git(root, *args):
    return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()


def config(root):
    p = load_json(root / "project.json")
    if p.get("schema_version") != 1:
        raise ValueError("Unsupported project schema")
    return p


def connect(root):
    local = root / ".research"
    local.mkdir(exist_ok=True)
    con = sqlite3.connect(local / "state.sqlite", timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS tasks (
          id TEXT PRIMARY KEY, spec TEXT NOT NULL, state TEXT NOT NULL,
          attempts INTEGER NOT NULL DEFAULT 0, updated TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS runs (
          id TEXT PRIMARY KEY, task_id TEXT NOT NULL, state TEXT NOT NULL,
          worktree TEXT NOT NULL, pid INTEGER, host TEXT NOT NULL,
          started TEXT NOT NULL, finished TEXT);
    """)
    for file in sorted((root / "tasks").glob("*.json")):
        spec = load_json(file)
        tid = spec.get("id", "")
        if not re.fullmatch(r"t-[a-f0-9]{12}", tid) or file.stem != tid:
            raise ValueError(f"Invalid task id or filename: {file}")
        if not isinstance(spec.get("instructions"), str) or not spec["instructions"].strip():
            raise ValueError(f"Missing instructions: {tid}")
        deps = spec.get("depends_on", [])
        if not isinstance(deps, list) or any(not isinstance(x, str) for x in deps):
            raise ValueError(f"Invalid dependencies: {tid}")
        seconds = spec.get("timeout_seconds", 900)
        if isinstance(seconds, bool) or not isinstance(seconds, int) or seconds <= 0:
            raise ValueError(f"Invalid timeout: {tid}")
        text = json.dumps(spec, sort_keys=True)
        old = con.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        if old is None:
            con.execute("INSERT INTO tasks(id,spec,state,updated) VALUES(?,?,?,?)",
                        (tid, text, "proposed", now()))
        elif old["spec"] != text or old["state"] == "withdrawn":
            if old["state"] == "running":
                raise ValueError(f"Task {tid} was edited while running; restore its specification")
            con.execute("UPDATE tasks SET spec=?, state='proposed', updated=? WHERE id=?",
                        (text, now(), tid))
    # A deleted specification must not leave an executable stale task behind.
    for row in con.execute("SELECT id,state FROM tasks").fetchall():
        if not (root / "tasks" / (row["id"] + ".json")).exists():
            if row["state"] == "running":
                raise ValueError(f"Running task specification is missing: {row['id']}")
            con.execute("UPDATE tasks SET state='withdrawn', updated=? WHERE id=?", (now(), row["id"]))
    con.commit()
    return con


@contextlib.contextmanager
def runner_lock(root):
    local = root / ".research"
    local.mkdir(exist_ok=True)
    with (local / "runner.lock").open("a") as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError("A runner is already active in this project")
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def configure(root, question, domain):
    if not question.strip():
        raise ValueError("The research question cannot be empty")
    p = config(root)
    if p["question"] and p["question"] != question:
        raise ValueError("This project already has a question; edit QUESTION.md and project.json deliberately")
    p.update(name=root.name, question=question, domain=domain)
    write_json(root / "project.json", p)
    brief = root / "QUESTION.md"
    text = brief.read_text()
    text = text.replace('Initialize this project with `python3 research.py configure --question "..." --domain ml`.',
                        question)
    brief.write_text(text)
    return p


def new_project(source, dest, question, domain, *, allow_nested=False, register=True):
    dest = dest.resolve()
    if dest.exists():
        raise ValueError("Destination already exists; choose a new directory")
    if dest == source or (source in dest.parents and not allow_nested):
        raise ValueError("Create independent projects outside the template directory")
    dest.mkdir(parents=True)
    for name in COPY_PATHS:
        origin, target = source / name, dest / name
        if origin.is_dir():
            shutil.copytree(origin, target, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        else:
            shutil.copy2(origin, target)
    # Start with an empty question, disabled execution, and no worker-specific configuration.
    p = load_json(source / "project.json")
    p.update(name=dest.name, question="", domain="general")
    p["execution"].update(enabled=False,
        worker_command=["codex", "exec", "--sandbox", "workspace-write", "-"], evaluator_command=[])
    write_json(dest / "project.json", p)
    (dest / "QUESTION.md").write_text((source / "docs" / "question-template.md").read_text())
    (dest / "tasks").mkdir()
    (dest / "tasks" / ".gitkeep").touch()
    (dest / "README.md").write_text(f"# {dest.name}\n\n{question}\n\nRead QUESTION.md, then [the workflow](docs/usage.md).\n")
    configure(dest, question, domain)
    git(dest, "init", "-b", "main")
    if register:
        registry = source / ".research" / "projects.json"
        entries = load_json(registry) if registry.exists() else []
        entries.append({"name": dest.name, "question": question, "domain": domain,
                        "path": str(dest), "created": now()})
        write_json(registry, entries)
    return dest


def add_task(root, title, instructions, kind="analysis", depends=(), timeout=900):
    if not title.strip() or not instructions.strip() or timeout <= 0:
        raise ValueError("Tasks need a title, instructions, and a positive timeout")
    with connect(root) as con:
        known = {r[0] for r in con.execute("SELECT id FROM tasks WHERE state != 'withdrawn'")}
        if set(depends) - known:
            raise ValueError("Dependencies must name existing task specifications")
    tid = "t-" + uuid.uuid4().hex[:12]
    write_json(root / "tasks" / (tid + ".json"), {
        "id": tid, "title": title, "instructions": instructions, "kind": kind,
        "depends_on": list(depends), "timeout_seconds": timeout, "created": now()})
    with connect(root):
        pass
    return tid


def set_ready(root, tid):
    with runner_lock(root), connect(root) as con:
        row = con.execute("SELECT state FROM tasks WHERE id=?", (tid,)).fetchone()
        if not row or row["state"] in {"running", "withdrawn"}:
            raise ValueError("Task does not exist, is withdrawn, or is still running")
        con.execute("UPDATE tasks SET state='ready',updated=? WHERE id=?", (now(), tid))


def pick_task(con):
    rows = con.execute("SELECT * FROM tasks WHERE state='ready' ORDER BY updated,id").fetchall()
    states = {r["id"]: r["state"] for r in con.execute("SELECT id,state FROM tasks")}
    for row in rows:
        spec = json.loads(row["spec"])
        if all(states.get(d) == "completed" for d in spec.get("depends_on", [])):
            return row, spec
    return None


def run_process(command, cwd, logdir, label, timeout, stdin=None, on_start=None):
    if timeout <= 0:
        return None, True
    with (logdir / f"{label}.stdout.log").open("w") as out, \
         (logdir / f"{label}.stderr.log").open("w") as err:
        proc = subprocess.Popen(command, cwd=cwd, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                stdout=out, stderr=err, text=True, start_new_session=True)
        try:
            if on_start:
                on_start(proc.pid)
            proc.communicate(stdin, timeout=timeout)
            # A completed worker may not leave ordinary background children consuming compute.
            try:
                os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            return proc.returncode, False
        except BaseException as exc:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            proc.wait()
            if not isinstance(exc, subprocess.TimeoutExpired):
                raise
            return proc.returncode, True


def copy_artifacts(source, dest, limit):
    if source.is_symlink() or not source.is_dir():
        raise ValueError("Worker did not create an ordinary artifacts directory")
    files, total = [], 0
    for path in sorted(source.rglob("*")):
        if path.is_symlink():
            raise ValueError("Artifact symlinks are not allowed")
        if path.is_dir():
            continue
        if not path.is_file():
            raise ValueError("Only ordinary artifact files are allowed")
        total += path.stat().st_size
        if total > limit:
            raise ValueError("Artifact size limit exceeded")
        files.append(path)
    dest.mkdir()
    for path in files:
        target = dest / path.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, target)
    return validate_result(dest)


def validate_result(artifacts):
    result = load_json(artifacts / "result.json")
    for field in ("summary", "claim"):
        if not isinstance(result.get(field), str) or not result[field].strip():
            raise ValueError(f"Result needs a nonempty {field}")
    if result.get("outcome") not in OUTCOMES:
        raise ValueError("Invalid worker outcome")
    if not isinstance(result.get("limitations"), list) or any(not isinstance(x, str) for x in result["limitations"]):
        raise ValueError("Result needs a list of limitations")
    evidence = result.get("evidence")
    if not isinstance(evidence, list) or not evidence:
        raise ValueError("Result needs evidence files")
    for item in evidence:
        if not isinstance(item, str) or not item:
            raise ValueError("Evidence paths must be nonempty strings")
        path = (artifacts / item).resolve()
        if artifacts.resolve() not in path.parents or not path.is_file():
            raise ValueError("Evidence must name existing files inside artifacts")
    return result


def manifest(folder):
    return {str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(folder.rglob("*")) if p.is_file() and p != folder / "manifest.json"}


def command_list(value, label):
    if not isinstance(value, list) or not value or any(not isinstance(x, str) or not x for x in value):
        raise ValueError(f"Configure a nonempty {label} argument list in project.json")
    return value


def run_tasks(root, max_tasks=1, max_seconds=900):
    if max_tasks <= 0 or max_seconds <= 0:
        raise ValueError("Task count and session duration must be positive")
    p = config(root)
    execution = p["execution"]
    if execution.get("enabled") is not True:
        raise ValueError("Execution is disabled. Define the question/evaluator and authorize execution first.")
    if not p.get("question", "").strip():
        raise ValueError("Configure a research question first")
    worker = command_list(execution.get("worker_command"), "worker_command")
    evaluator = command_list(execution.get("evaluator_command"), "evaluator_command")
    task_limit = execution.get("max_task_seconds", 900)
    artifact_limit = execution.get("max_artifact_bytes", 104857600)
    if any(isinstance(x, bool) or not isinstance(x, int) or x <= 0 for x in (task_limit, artifact_limit)):
        raise ValueError("Execution limits must be positive integers")
    deadline, results = time.monotonic() + max_seconds, []
    with runner_lock(root), connect(root) as con:
        if con.execute("SELECT 1 FROM tasks WHERE state='running'").fetchone():
            raise ValueError("Unresolved running task; inspect it and use recover before starting another run")
        if git(root, "status", "--porcelain"):
            raise ValueError("Commit the project configuration, task specifications, and code before execution")
        baseline = git(root, "rev-parse", "HEAD")
        for _ in range(max_tasks):
            chosen = pick_task(con)
            if chosen is None or time.monotonic() >= deadline:
                break
            row, spec = chosen
            runid = "r-" + uuid.uuid4().hex[:16]
            run = root / "runs" / runid
            run.mkdir(parents=True)
            wt = root / ".research" / "worktrees" / runid
            wt.parent.mkdir(parents=True, exist_ok=True)
            git(root, "worktree", "add", "-b", f"research/{runid}", str(wt), baseline)
            write_json(run / "task.json", spec)
            write_json(run / "project.json", p)
            record = {"id": runid, "task_id": row["id"], "baseline_commit": baseline,
                      "worktree": str(wt), "started": now(), "state": "worker_failed",
                      "claim_review": "pending_review", "worker_command": worker,
                      "evaluator_command": evaluator, "framework_version": VERSION}
            con.execute("UPDATE tasks SET state='running', attempts=attempts+1, updated=? WHERE id=?", (now(), row["id"]))
            con.execute("INSERT INTO runs(id,task_id,state,worktree,host,started) VALUES(?,?,?,?,?,?)",
                        (runid, row["id"], "running", str(wt), socket.gethostname(), now()))
            con.commit()

            def save_pid(pid):
                con.execute("UPDATE runs SET pid=? WHERE id=?", (pid, runid))
                con.commit()

            task_deadline = min(deadline, time.monotonic() + task_limit, time.monotonic() + spec["timeout_seconds"])
            prompt = ("Use $research-workflow. Complete only the task below within its stated scope. "
                      "Read QUESTION.md and AGENTS.md. Do not modify execution policy or evaluators, "
                      "run Git operations, launch other agents, or claim your own checks are independent. "
                      "Write artifacts/result.json as docs/result-format.md specifies. "
                      "Preserve useful negative findings.\n\n" + json.dumps(spec, indent=2))
            interrupted = False
            try:
                rc, timed_out = run_process(worker, wt, run, "worker", task_deadline-time.monotonic(), prompt, save_pid)
                record["worker_exit"] = rc
                if timed_out:
                    record["state"] = "timed_out"
                elif rc != 0:
                    record["state"] = "worker_failed"
                else:
                    record["state"] = "checks_failed"
                    record["worker_result"] = copy_artifacts(wt / "artifacts", run / "artifacts", artifact_limit)
                    # The command and code come from the original project, not the worker's copy.
                    args = [x.replace("{artifacts}", str(run / "artifacts"))
                             .replace("{task}", str(run / "task.json")) for x in evaluator]
                    rc, timed_out = run_process(args, root, run, "evaluator", task_deadline-time.monotonic(), on_start=save_pid)
                    record["evaluator_exit"] = rc
                    record["state"] = "timed_out" if timed_out else ("checks_passed" if rc == 0 else "checks_failed")
            except KeyboardInterrupt:
                record["state"], interrupted = "interrupted", True
            except (OSError, ValueError, KeyError, TypeError) as exc:
                record["error"] = str(exc)
            finally:
                # Include newly created source files, while respecting the project's Git exclusions.
                try:
                    git(wt, "add", "--intent-to-add", "--", ".")
                    patch = subprocess.check_output(["git", "-C", str(wt), "diff", "--binary", "HEAD"])
                    (run / "code.patch").write_bytes(patch)
                except subprocess.CalledProcessError as exc:
                    record["patch_error"] = str(exc)
                    record["state"] = "checks_failed"
                record["finished"] = now()
                write_json(run / "record.json", record)
                write_json(run / "manifest.json", manifest(run))
                task_state = "completed" if record["state"] == "checks_passed" else "needs_attention"
                con.execute("UPDATE tasks SET state=?,updated=? WHERE id=?", (task_state, now(), row["id"]))
                con.execute("UPDATE runs SET state=?,pid=NULL,finished=? WHERE id=?", (record["state"], now(), runid))
                con.commit()
            results.append(record)
            # A failed task never enters an automatic retry loop or starts another task unnoticed.
            if record["state"] != "checks_passed" or interrupted:
                break
    return results


def recover(root, runid):
    with runner_lock(root), connect(root) as con:
        row = con.execute("SELECT * FROM runs WHERE id=? AND state='running'", (runid,)).fetchone()
        if not row:
            raise ValueError("No running record with that id")
        if row["host"] != socket.gethostname():
            raise ValueError("Recovery must run on the original host after checking the worker")
        if row["pid"]:
            try:
                os.kill(row["pid"], 0)
            except ProcessLookupError:
                pass
            else:
                raise ValueError("Recorded worker/evaluator process is still present; inspect it first")
        record = {**dict(row), "state": "interrupted", "finished": now(), "claim_review": "pending_review",
                  "note": "Recovered after supervisor exit; retained worktree for inspection"}
        run = root / "runs" / runid
        write_json(run / "record.json", record)
        write_json(run / "manifest.json", manifest(run))
        con.execute("UPDATE runs SET state='interrupted',pid=NULL,finished=? WHERE id=?", (now(), runid))
        con.execute("UPDATE tasks SET state='needs_attention',updated=? WHERE id=?", (now(), row["task_id"]))
    return record


def status(root):
    with connect(root) as con:
        tasks = [{**dict(r), "spec": json.loads(r["spec"])} for r in con.execute("SELECT * FROM tasks ORDER BY updated")]
        runs = [dict(r) for r in con.execute("SELECT * FROM runs ORDER BY started")]
    return {"project": config(root), "tasks": tasks, "runs": runs}


def report(root):
    data = status(root)
    lines = [f"# {data['project']['name']}", "", data["project"]["question"] or "Question not configured.", "",
             "Run checks and scientific conclusions are separate. Claims remain pending review.", ""]
    for r in data["runs"]:
        record = load_json(root / "runs" / r["id"] / "record.json") if (root / "runs" / r["id"] / "record.json").exists() else r
        result = record.get("worker_result", {})
        lines += [f"- **{r['task_id']}**: {r['state']} — [evidence](runs/{r['id']}/record.json)"]
        if result:
            lines += [f"  - Worker interpretation: {result['outcome']}. {result['claim']}",
                      "  - Limitations: " + "; ".join(result["limitations"])]
    return "\n".join(lines) + "\n"


def demo(source):
    dest = source / ".research" / "demos" / ("demo-" + uuid.uuid4().hex[:8])
    new_project(source, dest, "Does this Newton approximation satisfy the specified numerical residual?", "math",
                allow_nested=True, register=False)
    p = config(dest)
    p["execution"].update(enabled=True, worker_command=[sys.executable, "examples/demo_worker.py"],
        evaluator_command=[sys.executable, "evaluators/demo_check.py", "{artifacts}"], max_task_seconds=15)
    write_json(dest / "project.json", p)
    tid = add_task(dest, "Check sqrt(2) approximation", "Run six Newton iterations, save the value, and report its limitations.")
    set_ready(dest, tid)
    git(dest, "add", ".")
    git(dest, "-c", "user.name=Research demo", "-c", "user.email=demo@example.invalid", "commit", "-m", "Initialize local numerical demo")
    records = run_tasks(dest, 1, 20)
    return {"project": str(dest), "model_calls": 0, "network_calls": 0, "runs": records}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.cwd())
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("new", "configure"):
        cmd = sub.add_parser(name)
        if name == "new":
            cmd.add_argument("path", type=Path)
        cmd.add_argument("--question", required=True)
        cmd.add_argument("--domain", choices=["math", "ml", "science", "general"], default="general")
    task = sub.add_parser("task").add_subparsers(dest="action", required=True)
    add = task.add_parser("add")
    add.add_argument("--title", required=True)
    add.add_argument("--instructions", required=True)
    add.add_argument("--kind", choices=["analysis", "experiment", "proof", "literature"], default="analysis")
    add.add_argument("--depends-on", nargs="*", default=[])
    add.add_argument("--timeout", type=int, default=900)
    task.add_parser("ready").add_argument("id")
    run = sub.add_parser("run")
    run.add_argument("--max-tasks", type=int, default=1)
    run.add_argument("--max-seconds", type=int, default=900)
    sub.add_parser("status")
    sub.add_parser("report")
    sub.add_parser("projects")
    sub.add_parser("recover").add_argument("id")
    sub.add_parser("demo")
    args = parser.parse_args()
    root = args.root.resolve()
    try:
        if args.command == "new":
            result = {"path": str(new_project(root, args.path, args.question, args.domain))}
        elif args.command == "configure":
            result = configure(root, args.question, args.domain)
        elif args.command == "task":
            if args.action == "add":
                result = {"id": add_task(root, args.title, args.instructions, args.kind, args.depends_on, args.timeout)}
            else:
                set_ready(root, args.id)
                result = {"id": args.id, "state": "ready"}
        elif args.command == "run":
            result = run_tasks(root, args.max_tasks, args.max_seconds)
            print(json.dumps(result, indent=2))
            return 1 if any(r["state"] != "checks_passed" for r in result) else 0
        elif args.command == "status":
            result = status(root)
        elif args.command == "report":
            print(report(root), end="")
            return 0
        elif args.command == "projects":
            path = root / ".research" / "projects.json"
            result = load_json(path) if path.exists() else []
        elif args.command == "recover":
            result = recover(root, args.id)
        else:
            result = demo(root)
        print(json.dumps(result, indent=2))
        return 0
    except (OSError, ValueError, KeyError, TypeError, sqlite3.Error, subprocess.CalledProcessError) as exc:
        print(f"research: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
