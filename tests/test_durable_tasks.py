"""Durability, concurrency and recovery assertions for the public task slice."""

import json
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from astraprep_showcase.durable_tasks import (
    IdempotencyConflict, StaleAttempt, StateConflict, TaskQueue,
)


class DurableTaskTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / "tasks.sqlite3"
        self.now = 100.0
        self.queue = TaskQueue(self.path, clock=lambda: self.now)

    def submit(self, teacher="teacher-a", key="request-1", request=None):
        return self.queue.submit(teacher, key, request or {"topic": "示例课题"})

    def read(self, task_id):
        return self.queue.get(task_id, "teacher-a")

    def test_receipt_requires_durable_task_operation_and_events(self):
        receipt = self.submit()
        self.assertEqual(receipt["status"], "QUEUED")
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 1)
            self.assertEqual(db.execute("SELECT status,attempt FROM operations").fetchone(), ("QUEUED", 1))
            self.assertEqual(db.execute("SELECT event FROM events ORDER BY sequence").fetchall(),
                             [("TASK_CREATED",), ("OPERATION_QUEUED",)])
        self.assertEqual(TaskQueue(self.path).get(receipt["task_id"], "teacher-a")["operation_id"], receipt["operation_id"])

    def test_operation_insert_failure_rolls_back_entire_submission(self):
        with sqlite3.connect(self.path) as db:
            db.execute("CREATE TRIGGER reject_operation BEFORE INSERT ON operations BEGIN SELECT RAISE(ABORT,'injected write failure'); END")
        with self.assertRaises(sqlite3.IntegrityError):
            self.submit()
        with sqlite3.connect(self.path) as db:
            for table in ("tasks", "operations", "events"):
                self.assertEqual(db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0)

    def test_canonical_idempotency_replays_without_extra_records(self):
        created = self.submit(request={"topic": "数学", "minutes": 45})
        replay = self.submit(request={"minutes": 45, "topic": "数学"})
        self.assertFalse(created["replayed"])
        self.assertTrue(replay["replayed"])
        self.assertEqual(created["task_id"], replay["task_id"])
        self.assertEqual(len(self.queue.events(created["task_id"], "teacher-a")), 2)

    def test_same_key_with_different_content_is_conflict(self):
        created = self.submit()
        with self.assertRaises(IdempotencyConflict):
            self.submit(request={"topic": "不同课题"})
        self.assertEqual(self.read(created["task_id"])["request"], {"topic": "示例课题"})

    def test_teacher_scopes_idempotency_and_task_access(self):
        first, other = self.submit(), self.submit(teacher="teacher-b")
        self.assertNotEqual(first["task_id"], other["task_id"])
        for action in (self.queue.get, self.queue.cancel, self.queue.retry, self.queue.events):
            with self.subTest(action=action.__name__), self.assertRaises(KeyError):
                action(first["task_id"], "teacher-b")

    def test_concurrent_submissions_create_one_task(self):
        with ThreadPoolExecutor(max_workers=6) as pool:
            receipts = list(pool.map(lambda _: self.submit(), range(6)))
        self.assertEqual(len({r["task_id"] for r in receipts}), 1)
        self.assertEqual(sum(not r["replayed"] for r in receipts), 1)

    def test_competing_workers_claim_only_once(self):
        self.submit()
        with ThreadPoolExecutor(max_workers=4) as pool:
            leases = list(pool.map(lambda i: self.queue.claim(f"worker-{i}"), range(4)))
        self.assertEqual(sum(lease is not None for lease in leases), 1)

    def test_retry_keeps_task_and_checkpoint_but_advances_attempt(self):
        task = self.submit()
        first = self.queue.claim("first")
        self.queue.checkpoint(first, "evidence", {"count": 2})
        self.queue.finish(first, error_code="MODEL_UNAVAILABLE")
        self.queue.retry(task["task_id"], "teacher-a")
        resumed = self.queue.claim("second")
        self.assertEqual((first.task_id, first.operation_id), (resumed.task_id, resumed.operation_id))
        self.assertEqual(resumed.attempt, 2)
        self.assertEqual(self.read(task["task_id"])["checkpoints"], {"evidence": {"count": 2}})
        with self.assertRaises(StaleAttempt):
            self.queue.finish(first, result={"old": True})
        self.queue.finish(resumed, result={"done": True})
        events = self.queue.events(task["task_id"], "teacher-a")
        self.assertEqual([e["event"] for e in events], [
            "TASK_CREATED", "OPERATION_QUEUED", "OPERATION_STARTED", "CHECKPOINT_SAVED",
            "OPERATION_FAILED", "OPERATION_REQUEUED", "OPERATION_STARTED", "OPERATION_SUCCEEDED",
        ])
        self.assertEqual([e["attempt"] for e in events], [1, 1, 1, 1, 1, 2, 2, 2])

    def test_new_process_finds_queued_task_and_completes_it(self):
        task = self.submit()
        script = """
import json, sys
from astraprep_showcase.durable_tasks import TaskQueue
queue = TaskQueue(sys.argv[1])
queue.run_one('new-service-worker', lambda request, checkpoints, save: {'done': True})
print(json.dumps(queue.get(sys.argv[2], 'teacher-a')))
"""
        result = subprocess.run([sys.executable, "-c", script, str(self.path), task["task_id"]],
                                cwd=Path(__file__).resolve().parents[1], capture_output=True, text=True, check=True)
        completed = json.loads(result.stdout)
        self.assertEqual(completed["status"], "SUCCEEDED")
        self.assertEqual(completed["task_id"], task["task_id"])
        self.assertEqual(completed["result"], {"done": True})

    def test_expired_work_requires_retry_and_keeps_checkpoint(self):
        task = self.submit()
        lease = self.queue.claim("dead-worker", lease_seconds=5)
        self.queue.checkpoint(lease, "evidence", {"saved": True})
        self.now += 6
        restarted = TaskQueue(self.path, clock=lambda: self.now)
        self.assertEqual(restarted.recover_expired(), 1)
        self.assertEqual(self.read(task["task_id"])["error_code"], "WORKER_LEASE_EXPIRED")
        self.assertIsNone(restarted.claim("new-worker"))
        with self.assertRaises(StaleAttempt):
            restarted.finish(lease, result={"late": True})
        restarted.retry(task["task_id"], "teacher-a")
        current = restarted.claim("new-worker")
        self.assertEqual(current.attempt, 2)
        self.assertEqual(self.read(task["task_id"])["checkpoints"], {"evidence": {"saved": True}})

    def test_heartbeat_preserves_live_execution(self):
        self.submit()
        lease = self.queue.claim("live-worker", lease_seconds=5)
        self.now += 4
        self.queue.heartbeat(lease, lease_seconds=5)
        self.now += 2
        self.assertEqual(self.queue.recover_expired(), 0)
        self.queue.finish(lease, result={"done": True})

    def test_cancelled_attempt_cannot_publish_after_retry(self):
        task = self.submit()
        old = self.queue.claim("worker")
        self.queue.cancel(task["task_id"], "teacher-a")
        self.queue.retry(task["task_id"], "teacher-a")
        new = self.queue.claim("worker")
        for action in (lambda: self.queue.checkpoint(old, "late", {}), lambda: self.queue.finish(old)):
            with self.assertRaises(StaleAttempt):
                action()
        self.queue.finish(new, result={"current": True})
        self.assertEqual(self.read(task["task_id"])["result"], {"current": True})

    def test_success_is_terminal_and_invalid_transitions_are_rejected(self):
        task = self.submit()
        with self.assertRaises(StateConflict):
            self.queue.retry(task["task_id"], "teacher-a")
        lease = self.queue.claim("worker")
        self.queue.finish(lease, result={"done": True})
        for action in (self.queue.cancel, self.queue.retry):
            with self.assertRaises(StateConflict):
                action(task["task_id"], "teacher-a")
        with self.assertRaises(StaleAttempt):
            self.queue.finish(lease, error_code="LATE_ERROR")

    def test_handler_failure_is_safe_and_resumes_completed_work(self):
        task, calls = self.submit(), []

        def interrupted(request, checkpoints, save):
            calls.append("evidence")
            save("evidence", {"saved": True})
            raise RuntimeError("private-provider-response")

        self.queue.run_one("first-worker", interrupted)
        self.assertEqual(self.read(task["task_id"])["error_code"], "HANDLER_FAILED")
        self.assertNotIn("private-provider-response", json.dumps(self.queue.events(task["task_id"], "teacher-a")))
        self.queue.retry(task["task_id"], "teacher-a")

        def resumed(request, checkpoints, save):
            if "evidence" not in checkpoints:
                calls.append("evidence")
            calls.append("material")
            save("material", {"done": True})
            return {"done": True}

        self.queue.run_one("second-worker", resumed)
        self.assertEqual(calls, ["evidence", "material"])
        self.assertEqual(self.read(task["task_id"])["status"], "SUCCEEDED")

    def test_checkpoint_is_immutable_and_duplicate_save_is_idempotent(self):
        task = self.submit()
        lease = self.queue.claim("worker")
        self.queue.checkpoint(lease, "evidence", {"count": 1})
        self.queue.checkpoint(lease, "evidence", {"count": 1})
        with self.assertRaises(StateConflict):
            self.queue.checkpoint(lease, "evidence", {"count": 2})
        self.assertEqual(sum(e["event"] == "CHECKPOINT_SAVED" for e in self.queue.events(task["task_id"], "teacher-a")), 1)

    def test_invalid_json_request_cannot_create_records(self):
        with self.assertRaises(ValueError):
            self.submit(request={"value": float("nan")})
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM tasks").fetchone()[0], 0)


if __name__ == "__main__":
    unittest.main()
