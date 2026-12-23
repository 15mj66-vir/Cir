"""SQLite-backed durable task queue with transactional worker leases.

Use a file-backed database on a local durable volume. SQLite serializes writers;
this is a small single-host backend, not a multi-host distributed broker.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
from collections.abc import Callable
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.task_queue import (
    LeaseError,
    QueueCapacityError,
    TaskLease,
    TaskSnapshot,
    TaskStatus,
)

_AUDIT_SELECT = (
    "SELECT event_id, task_id, department_id, event_type, worker_id, "
    "attempt, occurred_at FROM department_task_audit"
)


class SQLiteTaskQueue:
    """Durable, transactional task queue for a single host.

    Every state transition runs under BEGIN IMMEDIATE. Lease tokens fence stale
    workers; the database preserves task state across process restarts.
    """

    def __init__(
        self,
        database: str | Path,
        *,
        max_tasks: int = 10_000,
        max_attempts: int = 3,
        busy_timeout_ms: int = 5_000,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        if max_tasks < 1 or max_attempts < 1:
            raise ValueError("max_tasks and max_attempts must be positive")
        if busy_timeout_ms < 1:
            raise ValueError("busy_timeout_ms must be positive")
        self._database = str(database)
        self._max_tasks = max_tasks
        self._max_attempts = max_attempts
        self._busy_timeout_ms = busy_timeout_ms
        self._clock = clock or (lambda: datetime.now(UTC))
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(
            self._database, timeout=self._busy_timeout_ms / 1000, isolation_level=None
        )
        connection.row_factory = sqlite3.Row
        connection.execute(f"PRAGMA busy_timeout = {self._busy_timeout_ms}")
        connection.execute("PRAGMA foreign_keys = ON")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as db:
            db.execute("PRAGMA journal_mode = WAL")
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS department_tasks (
                    task_id TEXT PRIMARY KEY,
                    department_id TEXT,
                    envelope_json TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL,
                    attempts INTEGER NOT NULL DEFAULT 0,
                    worker_id TEXT,
                    lease_token TEXT,
                    lease_until TEXT,
                    last_error TEXT
                )
                """
            )
            columns = {row["name"] for row in db.execute("PRAGMA table_info(department_tasks)")}
            if "department_id" not in columns:
                db.execute("ALTER TABLE department_tasks ADD COLUMN department_id TEXT")
                rows = db.execute(
                    "SELECT task_id, envelope_json "
                    "FROM department_tasks WHERE department_id IS NULL"
                ).fetchall()
                for row in rows:
                    envelope = DepartmentTaskEnvelope.model_validate_json(row["envelope_json"])
                    db.execute(
                        "UPDATE department_tasks SET department_id = ? WHERE task_id = ?",
                        (envelope.department_id, row["task_id"]),
                    )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_department_tasks_claim "
                "ON department_tasks(department_id, status, created_at)"
            )
            db.execute(
                """
                CREATE TABLE IF NOT EXISTS department_task_audit (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id TEXT NOT NULL,
                    department_id TEXT,
                    event_type TEXT NOT NULL,
                    worker_id TEXT,
                    attempt INTEGER,
                    occurred_at TEXT NOT NULL
                )
                """
            )
            db.execute(
                "CREATE INDEX IF NOT EXISTS idx_department_task_audit_task "
                "ON department_task_audit(task_id, event_id)"
            )

    @staticmethod
    def _dt(value: datetime) -> str:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamps must be timezone-aware")
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _parse(value: str | None) -> datetime | None:
        return datetime.fromisoformat(value) if value is not None else None

    def _now(self) -> datetime:
        return self._clock().astimezone(UTC)

    @staticmethod
    def _fingerprint(envelope: DepartmentTaskEnvelope) -> tuple[str, str, str]:
        body = envelope.model_dump_json()
        canonical = json.dumps(
            envelope.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            allow_nan=False,
        )
        return (
            body,
            hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
            json.dumps(envelope.payload, sort_keys=True, separators=(",", ":"), allow_nan=False),
        )

    def _sweep(self, db: sqlite3.Connection, now: datetime) -> None:
        stamp = self._dt(now)
        expired = db.execute(
            "SELECT task_id, department_id, worker_id, attempts, status "
            "FROM department_tasks WHERE status IN (?, ?) AND expires_at <= ?",
            (TaskStatus.QUEUED.value, TaskStatus.LEASED.value, stamp),
        ).fetchall()
        for row in expired:
            self._audit(
                db,
                task_id=row["task_id"],
                department_id=row["department_id"],
                event_type="task_expired",
                worker_id=row["worker_id"],
                attempt=row["attempts"],
                occurred_at=now,
            )
        abandoned = db.execute(
            "SELECT task_id, department_id, worker_id, attempts "
            "FROM department_tasks WHERE status = ? AND lease_until <= ? "
            "AND expires_at > ?",
            (TaskStatus.LEASED.value, stamp, stamp),
        ).fetchall()
        for row in abandoned:
            self._audit(
                db,
                task_id=row["task_id"],
                department_id=row["department_id"],
                event_type="lease_expired",
                worker_id=row["worker_id"],
                attempt=row["attempts"],
                occurred_at=now,
            )
            if row["attempts"] >= self._max_attempts:
                self._audit(
                    db,
                    task_id=row["task_id"],
                    department_id=row["department_id"],
                    event_type="task_dead_lettered",
                    worker_id=row["worker_id"],
                    attempt=row["attempts"],
                    occurred_at=now,
                )
        db.execute(
            """
            UPDATE department_tasks
               SET status = ?, worker_id = NULL, lease_token = NULL, lease_until = NULL,
                   last_error = 'task deadline expired'
             WHERE status IN (?, ?) AND expires_at <= ?
            """,
            (TaskStatus.EXPIRED.value, TaskStatus.QUEUED.value, TaskStatus.LEASED.value, stamp),
        )
        db.execute(
            """
            UPDATE department_tasks
               SET status = CASE WHEN attempts >= ? THEN ? ELSE ? END,
                   worker_id = NULL, lease_token = NULL, lease_until = NULL,
                   last_error = 'worker lease expired'
             WHERE status = ? AND lease_until <= ? AND expires_at > ?
            """,
            (
                self._max_attempts,
                TaskStatus.FAILED.value,
                TaskStatus.QUEUED.value,
                TaskStatus.LEASED.value,
                stamp,
                stamp,
            ),
        )

    def _audit(
        self,
        db: sqlite3.Connection,
        *,
        task_id: str,
        department_id: str | None,
        event_type: str,
        worker_id: str | None = None,
        attempt: int | None = None,
        occurred_at: datetime | None = None,
    ) -> None:
        """Persist metadata-only lifecycle events in the state transition transaction."""
        db.execute(
            """
            INSERT INTO department_task_audit
                (task_id, department_id, event_type, worker_id, attempt, occurred_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                task_id,
                department_id,
                event_type,
                worker_id,
                attempt,
                self._dt(occurred_at or self._now()),
            ),
        )

    def audit_events(
        self,
        *,
        task_id: str | None = None,
        department_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, str | int | None]]:
        """Read bounded lifecycle metadata only; payloads, tokens and error text are excluded."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        clauses: list[str] = []
        params: list[str | int] = []
        if task_id is not None:
            clauses.append("task_id = ?")
            params.append(task_id)
        if department_id is not None:
            clauses.append("department_id = ?")
            params.append(department_id)
        where = f" WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(limit)
        with self._connect() as db:
            # WHERE holds fixed "column = ?" clauses; values are bound parameters.
            audit_sql = _AUDIT_SELECT + where + " ORDER BY event_id DESC LIMIT ?"  # nosec B608
            rows = db.execute(
                audit_sql,
                params,
            ).fetchall()
        return [dict(row) for row in rows]

    def enqueue(self, envelope: DepartmentTaskEnvelope) -> bool:
        if not isinstance(envelope, DepartmentTaskEnvelope):
            raise TypeError("envelope must be a DepartmentTaskEnvelope")
        now = self._now()
        if envelope.expires_at <= now:
            raise ValueError("task deadline must be in the future")
        body, fingerprint, payload = self._fingerprint(envelope)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            previous = db.execute(
                "SELECT fingerprint FROM department_tasks WHERE task_id = ?",
                (envelope.task_id,),
            ).fetchone()
            if previous is not None:
                if previous["fingerprint"] != fingerprint:
                    raise ValueError("task ID reused with different envelope")
                db.commit()
                return False
            count = db.execute("SELECT COUNT(*) AS n FROM department_tasks").fetchone()["n"]
            while count >= self._max_tasks:
                evicted = db.execute(
                    """
                    DELETE FROM department_tasks WHERE task_id = (
                        SELECT task_id FROM department_tasks
                         WHERE status IN (?, ?, ?) ORDER BY created_at LIMIT 1
                    )
                    """,
                    (TaskStatus.SUCCEEDED.value, TaskStatus.FAILED.value, TaskStatus.EXPIRED.value),
                )
                if evicted.rowcount == 0:
                    raise QueueCapacityError("task queue capacity exhausted by active tasks")
                count -= 1
            db.execute(
                """
                INSERT INTO department_tasks
                    (task_id, department_id, envelope_json, fingerprint, payload_json, status,
                     created_at, expires_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    envelope.task_id,
                    envelope.department_id,
                    body,
                    fingerprint,
                    payload,
                    TaskStatus.QUEUED.value,
                    self._dt(envelope.created_at),
                    self._dt(envelope.expires_at),
                ),
            )
            self._audit(
                db,
                task_id=envelope.task_id,
                department_id=envelope.department_id,
                event_type="task_enqueued",
                occurred_at=now,
            )
            db.commit()
            return True

    def claim(
        self, worker_id: str, lease_seconds: float = 30.0, *, department_id: str | None = None
    ) -> TaskLease | None:
        if not worker_id or len(worker_id) > 128:
            raise ValueError("worker_id must contain 1 to 128 characters")
        if department_id is not None and (not department_id or len(department_id) > 80):
            raise ValueError("department_id must contain 1 to 80 characters")
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            if department_id is None:
                row = db.execute(
                    "SELECT * FROM department_tasks WHERE status = ? "
                    "ORDER BY created_at, task_id LIMIT 1",
                    (TaskStatus.QUEUED.value,),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT * FROM department_tasks WHERE status = ? AND department_id = ? "
                    "ORDER BY created_at, task_id LIMIT 1",
                    (TaskStatus.QUEUED.value, department_id),
                ).fetchone()
            if row is None:
                db.commit()
                return None
            deadline = self._parse(row["expires_at"])
            lease_until = min(now + timedelta(seconds=lease_seconds), deadline)
            token = secrets.token_urlsafe(24)
            updated = db.execute(
                """
                UPDATE department_tasks
                   SET status = ?, attempts = attempts + 1, worker_id = ?,
                       lease_token = ?, lease_until = ?
                 WHERE task_id = ? AND status = ?
                """,
                (
                    TaskStatus.LEASED.value,
                    worker_id,
                    token,
                    self._dt(lease_until),
                    row["task_id"],
                    TaskStatus.QUEUED.value,
                ),
            )
            if updated.rowcount != 1:
                db.rollback()
                return None
            self._audit(
                db,
                task_id=row["task_id"],
                department_id=row["department_id"],
                event_type="lease_claimed",
                worker_id=worker_id,
                attempt=row["attempts"] + 1,
                occurred_at=now,
            )
            db.commit()
            return TaskLease(
                task_id=row["task_id"],
                worker_id=worker_id,
                lease_token=token,
                payload=json.loads(row["payload_json"]),
                attempt=row["attempts"] + 1,
                lease_until=lease_until,
                expires_at=deadline,
            )

    def _leased_row(
        self, db: sqlite3.Connection, task_id: str, worker_id: str, token: str, now: datetime
    ) -> sqlite3.Row:
        self._sweep(db, now)
        row = db.execute("SELECT * FROM department_tasks WHERE task_id = ?", (task_id,)).fetchone()
        if (
            row is None
            or row["status"] != TaskStatus.LEASED.value
            or row["worker_id"] != worker_id
            or row["lease_token"] != token
            or self._parse(row["lease_until"]) <= now
        ):
            raise LeaseError("lease is invalid, expired, or owned by another worker")
        return row

    def heartbeat(self, lease: TaskLease, lease_seconds: float = 30.0) -> datetime:
        if lease_seconds <= 0:
            raise ValueError("lease_seconds must be positive")
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._leased_row(db, lease.task_id, lease.worker_id, lease.lease_token, now)
            until = min(now + timedelta(seconds=lease_seconds), self._parse(row["expires_at"]))
            db.execute(
                "UPDATE department_tasks SET lease_until = ? WHERE task_id = ?",
                (self._dt(until), lease.task_id),
            )
            self._audit(
                db,
                task_id=lease.task_id,
                department_id=row["department_id"],
                event_type="lease_heartbeat",
                worker_id=lease.worker_id,
                attempt=row["attempts"],
                occurred_at=now,
            )
            db.commit()
            return until

    def acknowledge(self, lease: TaskLease) -> None:
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._leased_row(db, lease.task_id, lease.worker_id, lease.lease_token, now)
            db.execute(
                """
                UPDATE department_tasks SET status = ?, worker_id = NULL,
                    lease_token = NULL, lease_until = NULL, last_error = NULL
                 WHERE task_id = ?
                """,
                (TaskStatus.SUCCEEDED.value, lease.task_id),
            )
            self._audit(
                db,
                task_id=lease.task_id,
                department_id=row["department_id"],
                event_type="task_acknowledged",
                worker_id=lease.worker_id,
                attempt=row["attempts"],
                occurred_at=now,
            )
            db.commit()

    def reject(self, lease: TaskLease, reason: str, *, retryable: bool = True) -> None:
        if not reason:
            raise ValueError("a rejection reason is required")
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = self._leased_row(db, lease.task_id, lease.worker_id, lease.lease_token, now)
            status = (
                TaskStatus.QUEUED
                if retryable and row["attempts"] < self._max_attempts
                else TaskStatus.FAILED
            )
            db.execute(
                """
                UPDATE department_tasks SET status = ?, worker_id = NULL,
                    lease_token = NULL, lease_until = NULL, last_error = ?
                 WHERE task_id = ?
                """,
                (status.value, reason[:500], lease.task_id),
            )
            self._audit(
                db,
                task_id=lease.task_id,
                department_id=row["department_id"],
                event_type=(
                    "task_requeued" if status is TaskStatus.QUEUED else "task_dead_lettered"
                ),
                worker_id=lease.worker_id,
                attempt=row["attempts"],
                occurred_at=now,
            )
            db.commit()

    def get_envelope(
        self, task_id: str, *, department_id: str | None = None
    ) -> DepartmentTaskEnvelope | None:
        """Return the immutable original task envelope for provenance hand-offs."""
        with self._connect() as db:
            if department_id is None:
                row = db.execute(
                    "SELECT envelope_json FROM department_tasks WHERE task_id = ?",
                    (task_id,),
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT envelope_json FROM department_tasks "
                    "WHERE task_id = ? AND department_id = ?",
                    (task_id, department_id),
                ).fetchone()
        if row is None:
            return None
        return DepartmentTaskEnvelope.model_validate_json(row["envelope_json"])

    def get(self, task_id: str, *, department_id: str | None = None) -> TaskSnapshot | None:
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            if department_id is None:
                row = db.execute(
                    "SELECT * FROM department_tasks WHERE task_id = ?", (task_id,)
                ).fetchone()
            else:
                row = db.execute(
                    "SELECT * FROM department_tasks WHERE task_id = ? AND department_id = ?",
                    (task_id, department_id),
                ).fetchone()
            db.commit()
        if row is None:
            return None
        return TaskSnapshot(
            task_id=row["task_id"],
            status=TaskStatus(row["status"]),
            attempts=row["attempts"],
            created_at=self._parse(row["created_at"]),
            expires_at=self._parse(row["expires_at"]),
            worker_id=row["worker_id"],
            lease_until=self._parse(row["lease_until"]),
            last_error=row["last_error"],
        )

    def dead_letters(
        self,
        *,
        department_id: str | None = None,
        limit: int = 100,
    ) -> list[TaskSnapshot]:
        """List terminal failed tasks with bounded, department-scoped metadata."""
        if not 1 <= limit <= 1000:
            raise ValueError("limit must be between 1 and 1000")
        if department_id is not None and (not department_id or len(department_id) > 80):
            raise ValueError("department_id must contain 1 to 80 characters")
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            if department_id is None:
                rows = db.execute(
                    "SELECT * FROM department_tasks WHERE status = ? "
                    "ORDER BY created_at, task_id LIMIT ?",
                    (TaskStatus.FAILED.value, limit),
                ).fetchall()
            else:
                rows = db.execute(
                    "SELECT * FROM department_tasks WHERE status = ? "
                    "AND department_id = ? ORDER BY created_at, task_id LIMIT ?",
                    (TaskStatus.FAILED.value, department_id, limit),
                ).fetchall()
            db.commit()
        return [
            TaskSnapshot(
                task_id=row["task_id"],
                status=TaskStatus(row["status"]),
                attempts=row["attempts"],
                created_at=self._parse(row["created_at"]),
                expires_at=self._parse(row["expires_at"]),
                worker_id=row["worker_id"],
                lease_until=self._parse(row["lease_until"]),
                last_error=row["last_error"],
            )
            for row in rows
        ]

    def counts_by_department(self) -> dict[str, dict[str, int]]:
        """Return swept task counts grouped by department without exposing payloads."""
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            rows = db.execute(
                "SELECT department_id, status, COUNT(*) AS n "
                "FROM department_tasks GROUP BY department_id, status "
                "ORDER BY department_id, status"
            ).fetchall()
            db.commit()
        result: dict[str, dict[str, int]] = {}
        for row in rows:
            department = row["department_id"]
            if department is None:
                continue
            counts = result.setdefault(department, {status.value: 0 for status in TaskStatus})
            counts[row["status"]] = row["n"]
        return result

    def counts(self) -> dict[str, int]:
        now = self._now()
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            self._sweep(db, now)
            rows = db.execute(
                "SELECT status, COUNT(*) AS n FROM department_tasks GROUP BY status"
            ).fetchall()
            db.commit()
        counts = {status.value: 0 for status in TaskStatus}
        counts.update({row["status"]: row["n"] for row in rows})
        return counts
