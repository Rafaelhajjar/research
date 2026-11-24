"""Behavioral tests: no model calls, network, paid compute, or external mutations."""
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("research", SOURCE / "research.py")
r = importlib.util.module_from_spec(spec)
spec.loader.exec_module(r)


class ResearchTests(unittest.TestCase):
    def setUp(self):
        scratch = SOURCE / ".research" / "test-workspaces"
        scratch.mkdir(parents=True, exist_ok=True)
        self.tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "question"
        r.new_project(SOURCE, self.root, "Does the numerical residual meet the target?", "math",
                      allow_nested=True, register=False)

    def execution(self, worker=None, evaluator=None):
        p = r.config(self.root)
        p["execution"].update(enabled=True,
            worker_command=worker or [sys.executable, "examples/demo_worker.py"],
            evaluator_command=evaluator or [sys.executable, "evaluators/demo_check.py", "{artifacts}"],
            max_task_seconds=10)
        r.write_json(self.root / "project.json", p)

    def task(self, depends=(), timeout=10):
        tid = r.add_task(self.root, "Numerical check", "Save a Newton approximation and limitations.",
                         depends=depends, timeout=timeout)
        r.set_ready(self.root, tid)
        return tid

    def commit(self):
        r.git(self.root, "add", ".")
        r.git(self.root, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
              "commit", "-m", "Freeze test protocol")

    def test_new_project_starts_clean_disabled_and_independent(self):
        self.assertFalse(r.config(self.root)["execution"]["enabled"])
        self.assertEqual(r.config(self.root)["question"], "Does the numerical residual meet the target?")
        self.assertEqual(list((self.root / "tasks").glob("*.json")), [])
        self.assertTrue((self.root / ".git").is_dir())
        self.assertFalse((self.root / "runs").exists())
        self.assertIn("Does the numerical residual", (self.root / "QUESTION.md").read_text())

    def test_existing_destination_is_never_overwritten(self):
        marker = self.root / "keep.txt"
        marker.write_text("keep")
        with self.assertRaises(ValueError):
            r.new_project(SOURCE, self.root, "Another question", "ml")
        self.assertEqual(marker.read_text(), "keep")

    def test_execution_requires_enablement_and_evaluator(self):
        with self.assertRaisesRegex(ValueError, "disabled"):
            r.run_tasks(self.root)
        p = r.config(self.root)
        p["execution"]["enabled"] = True
        r.write_json(self.root / "project.json", p)
        with self.assertRaisesRegex(ValueError, "evaluator_command"):
            r.run_tasks(self.root)

    def test_string_false_does_not_enable_execution(self):
        self.execution()
        p = r.config(self.root)
        p["execution"]["enabled"] = "false"
        r.write_json(self.root / "project.json", p)
        with self.assertRaisesRegex(ValueError, "disabled"):
            r.run_tasks(self.root)

    def test_nested_manifests_are_hashed_as_evidence(self):
        folder = self.root / "evidence"
        r.write_json(folder / "artifacts" / "manifest.json", {"data": "important"})
        r.write_json(folder / "manifest.json", {})
        hashes = r.manifest(folder)
        self.assertIn("artifacts/manifest.json", hashes)
        self.assertNotIn("manifest.json", hashes)

    def test_uncommitted_inputs_are_refused(self):
        self.execution()
        self.task()
        with self.assertRaisesRegex(ValueError, "Commit"):
            r.run_tasks(self.root)

    def test_complete_run_saves_reproducible_evidence(self):
        self.execution()
        tid = self.task()
        self.commit()
        records = r.run_tasks(self.root, 1, 10)
        self.assertEqual(records[0]["state"], "checks_passed")
        self.assertEqual(records[0]["claim_review"], "pending_review")
        folder = self.root / "runs" / records[0]["id"]
        manifest = r.load_json(folder / "manifest.json")
        for name, sha in manifest.items():
            self.assertEqual(hashlib.sha256((folder / name).read_bytes()).hexdigest(), sha)
        self.assertEqual(r.status(self.root)["tasks"][0]["state"], "completed")
        self.assertIn(tid, r.report(self.root))
        self.assertEqual(r.git(self.root, "status", "--porcelain"), "")

    def test_negative_finding_can_pass_the_protocol(self):
        code = ("exec(open('examples/demo_worker.py').read()); "
                "p=out/'result.json'; d=json.loads(p.read_text()); "
                "d['outcome']='weakens'; p.write_text(json.dumps(d))")
        self.execution(worker=[sys.executable, "-c", code])
        self.task()
        self.commit()
        record = r.run_tasks(self.root, 1, 10)[0]
        self.assertEqual(record["state"], "checks_passed")
        self.assertEqual(record["worker_result"]["outcome"], "weakens")

    def test_worker_cannot_swap_the_original_evaluator(self):
        code = ("exec(open('examples/demo_worker.py').read()); "
                "(out/'metrics.json').write_text('{\"x\": 7}'); "
                "Path('evaluators/demo_check.py').write_text('raise SystemExit(0)')")
        self.execution(worker=[sys.executable, "-c", code])
        self.task()
        self.commit()
        record = r.run_tasks(self.root, 1, 10)[0]
        self.assertEqual(record["state"], "checks_failed")
        self.assertIn("Numerical residual", (self.root / "runs" / record["id"] / "evaluator.stderr.log").read_text())

    def test_invalid_evidence_cannot_pass(self):
        code = ("exec(open('examples/demo_worker.py').read()); "
                "p=out/'result.json'; d=json.loads(p.read_text()); "
                "d['evidence']=['missing.csv']; p.write_text(json.dumps(d))")
        self.execution(worker=[sys.executable, "-c", code])
        self.task()
        self.commit()
        record = r.run_tasks(self.root, 1, 10)[0]
        self.assertEqual(record["state"], "checks_failed")
        self.assertIn("Evidence", record["error"])

    def test_symlinks_and_escape_paths_are_rejected(self):
        artifacts = self.root / "test-artifacts"
        artifacts.mkdir()
        (artifacts / "link").symlink_to(self.root / "project.json")
        with self.assertRaisesRegex(ValueError, "symlinks"):
            r.copy_artifacts(artifacts, self.root / "copy", 10000)
        (artifacts / "link").unlink()
        r.write_json(artifacts / "result.json", {"summary": "x", "claim": "x", "outcome": "supports",
                                               "limitations": [], "evidence": ["../project.json"]})
        with self.assertRaisesRegex(ValueError, "inside artifacts"):
            r.validate_result(artifacts)

    def test_artifact_limit_is_enforced(self):
        artifacts = self.root / "test-artifacts"
        artifacts.mkdir()
        (artifacts / "large.bin").write_bytes(b"a" * 20)
        with self.assertRaisesRegex(ValueError, "size limit"):
            r.copy_artifacts(artifacts, self.root / "copy", 10)

    def test_timeout_and_failure_stop_the_batch(self):
        self.execution(worker=[sys.executable, "-c", "import time; time.sleep(30)"])
        self.task(timeout=1)
        self.task(timeout=1)
        self.commit()
        records = r.run_tasks(self.root, 2, 10)
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["state"], "timed_out")
        self.assertEqual(sorted(x["state"] for x in r.status(self.root)["tasks"]), ["needs_attention", "ready"])

    def test_dependency_order_and_bounded_batch(self):
        self.execution()
        first = self.task()
        second = self.task(depends=[first])
        self.task(depends=[second])
        self.commit()
        records = r.run_tasks(self.root, 2, 10)
        self.assertEqual([x["task_id"] for x in records], [first, second])
        self.assertEqual(len([x for x in r.status(self.root)["tasks"] if x["state"] == "ready"]), 1)

    def test_edited_and_deleted_tasks_are_not_silently_executed(self):
        tid = self.task()
        path = self.root / "tasks" / (tid + ".json")
        d = r.load_json(path)
        d["instructions"] = "A different experiment"
        r.write_json(path, d)
        self.assertEqual(r.status(self.root)["tasks"][0]["state"], "proposed")
        path.unlink()
        self.assertEqual(r.status(self.root)["tasks"][0]["state"], "withdrawn")
        r.write_json(path, d)
        self.assertEqual(r.status(self.root)["tasks"][0]["state"], "proposed")

    def test_single_runner_lock(self):
        with r.runner_lock(self.root):
            with self.assertRaisesRegex(ValueError, "already active"):
                with r.runner_lock(self.root):
                    pass

    def test_recovery_refuses_a_present_process_and_preserves_others(self):
        tid = self.task()
        with r.connect(self.root) as con:
            con.execute("UPDATE tasks SET state='running' WHERE id=?", (tid,))
            con.execute("INSERT INTO runs(id,task_id,state,worktree,pid,host,started) VALUES(?,?,?,?,?,?,?)",
                        ("stale", tid, "running", "/retained", os.getpid(), socket.gethostname(), r.now()))
        with self.assertRaisesRegex(ValueError, "still present"):
            r.recover(self.root, "stale")
        with r.connect(self.root) as con:
            con.execute("UPDATE runs SET pid=NULL WHERE id='stale'")
        recovered = r.recover(self.root, "stale")
        self.assertEqual(recovered["state"], "interrupted")
        self.assertEqual(r.status(self.root)["tasks"][0]["state"], "needs_attention")

    def test_source_changes_are_preserved_without_merging(self):
        code = ("exec(open('examples/demo_worker.py').read()); "
                "Path('candidate.py').write_text('answer = 42\\n')")
        self.execution(worker=[sys.executable, "-c", code])
        self.task()
        self.commit()
        record = r.run_tasks(self.root, 1, 10)[0]
        patch = (self.root / "runs" / record["id"] / "code.patch").read_text()
        self.assertIn("answer = 42", patch)
        self.assertFalse((self.root / "candidate.py").exists())
        self.assertTrue((Path(record["worktree"]) / "candidate.py").exists())


if __name__ == "__main__":
    unittest.main()
