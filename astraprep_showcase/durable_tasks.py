"""A small, sanitized task-lifecycle example based on AstraPrep's design.

Only standard-library SQLite and JSON are used. This is a runnable teaching
slice, not the private application's scheduler or model integration. Each
method owns its connection; BEGIN IMMEDIATE serializes competing writers.
"""

import hashlib
import json
import sqlite3
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from time import time
from uuid import uuid4


TRANSITIONS = {
    "QUEUED": {"RUNNING", "CANCELLED"},
    "RUNNING": {"SUCCEEDED", "FAILED", "CANCELLED"},
    "FAILED": {"QUEUED"},
    "CANCELLED": {"QUEUED"},
    "SUCCEEDED": set(),
}


class IdempotencyConflict(ValueError):
    """The same teacher and key were used with different request content."""


class StateConflict(ValueError):
    """The requested transition is invalid in the current state."""


class StaleAttempt(StateConflict):
    """A cancelled, expired or superseded worker cannot publish a result."""


@dataclass(frozen=True)
class Lease:
    task_id: str
    operation_id: str
    attempt: int
    owner: str


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"), allow_nan=False)


class TaskQueue:
    """One durable operation per task, with scoped idempotency and event logs.

    teacher_id is supplied by a trusted API identity, not authenticated here.
    Queued work is discoverable after restart. Expired running work becomes
    FAILED and requires explicit retry. Execution itself is driven by run_one.
    """

    def __init__(self, path, *, clock=time):
        self.path = Path(path)
        self.clock = clock
        with self._connection() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tasks (
                    task_id TEXT PRIMARY KEY,
                    teacher_id TEXT NOT NULL,
                    idempotency_key TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    request_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    UNIQUE(teacher_id, idempotency_key)
                );
                CREATE TABLE IF NOT EXISTS operations (
                    operation_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL UNIQUE REFERENCES tasks(task_id),
                    status TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    owner TEXT,
                    lease_until REAL,
                    checkpoint_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT,
                    error_code TEXT
                );
                CREATE TABLE IF NOT EXISTS events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL REFERENCES tasks(task_id),
                    event TEXT NOT NULL,
                    attempt INTEGER NOT NULL,
                    at REAL NOT NULL,
                    details_json TEXT NOT NULL
                );
            """)

    @contextmanager
    def _connection(self):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA synchronous=FULL")
        try:
            yield db
        finally:
            db.close()

    @contextmanager
    def _write(self):
        with self._connection() as db:
            db.execute("BEGIN IMMEDIATE")
            try:
                yield db
                db.commit()
            except BaseException:
                db.rollback()
                raise

    @staticmethod
    def _row(db, task_id, teacher_id=None):
        row = db.execute("""
            SELECT t.*, o.operation_id, o.attempt, o.owner, o.lease_until,
                   o.checkpoint_json, o.result_json, o.error_code
            FROM tasks t JOIN operations o USING(task_id) WHERE t.task_id=?
        """, (task_id,)).fetchone()
        if row is None or (teacher_id is not None and row["teacher_id"] != teacher_id):
            raise KeyError("Task not found for this teacher")
        return row

    @staticmethod
    def _snapshot(row):
        return {key: row[key] for key in (
            "task_id", "operation_id", "status", "attempt", "error_code"
        )} | {
            "request": json.loads(row["request_json"]),
            "checkpoints": json.loads(row["checkpoint_json"]),
            "result": json.loads(row["result_json"]) if row["result_json"] is not None else None,
        }

    def _event(self, db, row, event, **details):
        db.execute("INSERT INTO events(task_id,event,attempt,at,details_json) VALUES(?,?,?,?,?)",
                   (row["task_id"], event, row["attempt"], self.clock(), _json(details)))

    @staticmethod
    def _transition(db, row, target):
        if target not in TRANSITIONS[row["status"]]:
            raise StateConflict(f"Invalid transition {row['status']} -> {target}")
        db.execute("UPDATE tasks SET status=? WHERE task_id=?", (target, row["task_id"]))
        db.execute("UPDATE operations SET status=? WHERE operation_id=?", (target, row["operation_id"]))

    def submit(self, teacher_id, key, request):
        if not all(isinstance(v, str) and v.strip() for v in (teacher_id, key)) or not isinstance(request, dict):
            raise ValueError("Teacher, idempotency key and JSON object are required")
        encoded = _json(request)
        fingerprint = hashlib.sha256(encoded.encode()).hexdigest()
        with self._write() as db:
            existing = db.execute("SELECT task_id FROM tasks WHERE teacher_id=? AND idempotency_key=?",
                                  (teacher_id, key)).fetchone()
            if existing:
                row = self._row(db, existing["task_id"])
                if row["fingerprint"] != fingerprint:
                    raise IdempotencyConflict("Key already identifies different content")
                return self._snapshot(row) | {"replayed": True}
            task_id, operation_id = "prep_" + uuid4().hex, "op_" + uuid4().hex
            db.execute("INSERT INTO tasks VALUES(?,?,?,?,?,?)",
                       (task_id, teacher_id, key, fingerprint, encoded, "QUEUED"))
            db.execute("INSERT INTO operations(operation_id,task_id,status,attempt) VALUES(?,?,?,1)",
                       (operation_id, task_id, "QUEUED"))
            row = self._row(db, task_id)
            self._event(db, row, "TASK_CREATED")
            self._event(db, row, "OPERATION_QUEUED")
            receipt = self._snapshot(row) | {"replayed": False}
        # A caller may return HTTP 202 only after this transaction has committed.
        return receipt

    def get(self, task_id, teacher_id):
        with self._connection() as db:
            return self._snapshot(self._row(db, task_id, teacher_id))

    def claim(self, owner, *, lease_seconds=30):
        if not isinstance(owner, str) or not owner.strip() or lease_seconds <= 0:
            raise ValueError("Worker identity and positive lease are required")
        with self._write() as db:
            candidate = db.execute("SELECT task_id FROM operations WHERE status='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
            if candidate is None:
                return None
            row = self._row(db, candidate["task_id"])
            self._transition(db, row, "RUNNING")
            db.execute("UPDATE operations SET owner=?,lease_until=? WHERE operation_id=?",
                       (owner, self.clock() + lease_seconds, row["operation_id"]))
            self._event(db, row, "OPERATION_STARTED")
            return Lease(row["task_id"], row["operation_id"], row["attempt"], owner)

    def _guard(self, db, lease):
        row = self._row(db, lease.task_id)
        if (row["status"] != "RUNNING" or row["operation_id"] != lease.operation_id
                or row["attempt"] != lease.attempt or row["owner"] != lease.owner
                or row["lease_until"] <= self.clock()):
            raise StaleAttempt("Attempt no longer owns a live execution")
        return row

    def checkpoint(self, lease, name, output):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Checkpoint name is required")
        _json(output)
        with self._write() as db:
            row = self._guard(db, lease)
            saved = json.loads(row["checkpoint_json"])
            if name in saved:
                if _json(saved[name]) != _json(output):
                    raise StateConflict("Completed checkpoint cannot be overwritten")
                return
            saved[name] = output
            db.execute("UPDATE operations SET checkpoint_json=? WHERE operation_id=?",
                       (_json(saved), lease.operation_id))
            self._event(db, row, "CHECKPOINT_SAVED", checkpoint=name)

    def heartbeat(self, lease, *, lease_seconds=30):
        if lease_seconds <= 0:
            raise ValueError("Lease must be positive")
        with self._write() as db:
            self._guard(db, lease)
            db.execute("UPDATE operations SET lease_until=? WHERE operation_id=?",
                       (self.clock() + lease_seconds, lease.operation_id))

    def finish(self, lease, *, result=None, error_code=None):
        encoded = _json(result)
        if error_code is not None and (not isinstance(error_code, str) or not error_code.strip()):
            raise ValueError("Error code must be a nonempty string")
        with self._write() as db:
            row = self._guard(db, lease)
            target = "FAILED" if error_code is not None else "SUCCEEDED"
            self._transition(db, row, target)
            db.execute("UPDATE operations SET result_json=?,error_code=?,lease_until=NULL WHERE operation_id=?",
                       (None if error_code is not None else encoded, error_code, lease.operation_id))
            self._event(db, row, "OPERATION_" + target, error_code=error_code)

    def cancel(self, task_id, teacher_id):
        with self._write() as db:
            row = self._row(db, task_id, teacher_id)
            self._transition(db, row, "CANCELLED")
            db.execute("UPDATE operations SET owner=NULL,lease_until=NULL WHERE task_id=?", (task_id,))
            self._event(db, row, "OPERATION_CANCELLED")

    def retry(self, task_id, teacher_id):
        with self._write() as db:
            row = self._row(db, task_id, teacher_id)
            self._transition(db, row, "QUEUED")
            db.execute("""UPDATE operations SET attempt=attempt+1,owner=NULL,lease_until=NULL,
                          result_json=NULL,error_code=NULL WHERE task_id=?""", (task_id,))
            self._event(db, self._row(db, task_id), "OPERATION_REQUEUED")

    def recover_expired(self):
        with self._write() as db:
            expired = db.execute("SELECT task_id FROM operations WHERE status='RUNNING' AND lease_until<=?",
                                 (self.clock(),)).fetchall()
            for item in expired:
                row = self._row(db, item["task_id"])
                self._transition(db, row, "FAILED")
                db.execute("UPDATE operations SET error_code='WORKER_LEASE_EXPIRED',owner=NULL,lease_until=NULL WHERE task_id=?",
                           (row["task_id"],))
                self._event(db, row, "LEASE_EXPIRED")
            return len(expired)

    def events(self, task_id, teacher_id):
        with self._connection() as db:
            self._row(db, task_id, teacher_id)
            return [dict(row) for row in db.execute(
                "SELECT sequence,event,attempt,at,details_json FROM events WHERE task_id=? ORDER BY sequence",
                (task_id,))]

    def run_one(self, owner, handler):
        """Synchronously execute one queued job; a service can call this in a thread.

        handler(request, checkpoints, save) performs controlled demo work. Real
        external side effects need their own idempotency key; checkpoints alone
        do not guarantee that a remote call was executed exactly once.
        """
        self.recover_expired()
        lease = self.claim(owner)
        if lease is None:
            return False
        try:
            with self._connection() as db:
                snapshot = self._snapshot(self._guard(db, lease))
            result = handler(snapshot["request"], snapshot["checkpoints"],
                             lambda name, value: self.checkpoint(lease, name, value))
        except StaleAttempt:
            return True
        except Exception:
            try:
                self.finish(lease, error_code="HANDLER_FAILED")
            except StaleAttempt:
                pass
        else:
            try:
                self.finish(lease, result=result)
            except StaleAttempt:
                pass
        return True


def main():
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "showcase.sqlite3"
        queue = TaskQueue(path)
        created = queue.submit("demo-teacher", "lesson-request", {"topic": "示例课题"})

        def interrupted(request, checkpoints, save):
            save("evidence", {"verified_items": 2})
            raise RuntimeError("Simulated interruption after a saved checkpoint")

        queue.run_one("worker-before-restart", interrupted)
        reopened = TaskQueue(path)
        reopened.retry(created["task_id"], "demo-teacher")

        def resumed(request, checkpoints, save):
            assert "evidence" in checkpoints
            save("material", {"kind": "lesson_plan", "demo": True})
            return {"message": "已复用检查点并完成示例任务"}

        reopened.run_one("worker-after-restart", resumed)
        print(json.dumps({"task": reopened.get(created["task_id"], "demo-teacher"),
                          "events": reopened.events(created["task_id"], "demo-teacher")},
                         ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
