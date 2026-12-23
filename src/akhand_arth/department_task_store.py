"""Durable SQLite task ledger for department envelopes.

SQLite serializes claims with BEGIN IMMEDIATE. This is a single-database queue,
not a distributed message broker; workers must still use bounded leases.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from functools import wraps
from pathlib import Path
from threading import RLock
from typing import Any

from .contracts import Contract, RoutedTaskEnvelope, TaskStatus
from .department_output_access import PreparedDepartmentOutput


def _serialized(method: Callable[..., Any]) -> Callable[..., Any]:
    @wraps(method)
    def wrapped(self: SqliteDepartmentTaskStore, *args: Any, **kwargs: Any) -> Any:
        with self._lock:
            return method(self, *args, **kwargs)

    return wrapped


_CLAIM_SQL_HEAD = """
    SELECT task_id, envelope_json, attempts, expires_at FROM department_tasks
    WHERE expires_at > ? AND (
        status = 'queued' OR
        (status = 'running' AND lease_until <= ?)
    )"""
_CLAIM_SQL_TAIL = " ORDER BY created_at, task_id LIMIT 1"


class DepartmentTaskLease(Contract):
    envelope: RoutedTaskEnvelope
    lease_token: int


class SqliteDepartmentTaskStore:
    def __init__(self, path: str | Path) -> None:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()
        self._db = sqlite3.connect(
            target, isolation_level=None, timeout=10, check_same_thread=False
        )
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("PRAGMA synchronous=FULL")
        self._db.execute("PRAGMA busy_timeout=10000")
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS department_tasks (
                task_id TEXT PRIMARY KEY,
                correlation_id TEXT NOT NULL,
                department_id TEXT NOT NULL,
                schema_version TEXT NOT NULL,
                envelope_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (
                    status IN ('queued','running','completed','failed','cancelled','expired')
                ),
                attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
                lease_until TEXT,
                result_json TEXT,
                last_error TEXT,
                created_at TEXT NOT NULL,
                expires_at TEXT NOT NULL
            )
            """
        )
        self._db.execute(
            "CREATE INDEX IF NOT EXISTS idx_department_tasks_ready "
            "ON department_tasks(status, lease_until, created_at)"
        )
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS department_outputs (
                department_id TEXT NOT NULL,
                output_scope TEXT NOT NULL,
                record_id TEXT NOT NULL,
                principal_id TEXT NOT NULL,
                credential_id TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                PRIMARY KEY (department_id, output_scope, record_id)
            )
            """
        )
        self._db.execute(
            """
            CREATE TABLE IF NOT EXISTS department_worker_heartbeats (
                worker_id TEXT PRIMARY KEY,
                department_ids_json TEXT NOT NULL,
                status TEXT NOT NULL CHECK (status IN ('running','stopped','degraded')),
                last_heartbeat_at TEXT NOT NULL,
                last_error TEXT
            )
            """
        )

    @staticmethod
    def _iso(value: datetime) -> str:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("timestamps must be timezone-aware")
        return value.astimezone(UTC).isoformat()

    @staticmethod
    def _json(value: Any) -> str:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)

    @staticmethod
    def _load_json(value: str) -> Any:
        def reject_constant(constant: str) -> None:
            raise ValueError(f"invalid JSON numeric constant: {constant}")

        return json.loads(value, parse_constant=reject_constant)

    @_serialized
    def enqueue(self, envelope: RoutedTaskEnvelope) -> bool:
        if envelope.status is not TaskStatus.QUEUED:
            raise ValueError("only queued envelopes may be enqueued")
        body = self._json(envelope.model_dump(mode="json"))
        values = (
            envelope.task_id,
            envelope.correlation_id,
            envelope.department_id,
            envelope.schema_version,
            body,
            TaskStatus.QUEUED.value,
            self._iso(envelope.created_at),
            self._iso(envelope.expires_at),
        )
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT envelope_json FROM department_tasks WHERE task_id = ?",
                (envelope.task_id,),
            ).fetchone()
            if row:
                if row[0] != body:
                    raise ValueError("task_id already exists with a different envelope")
                self._db.execute("COMMIT")
                return False
            self._db.execute(
                """
                INSERT INTO department_tasks (
                    task_id, correlation_id, department_id, schema_version,
                    envelope_json, status, created_at, expires_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                values,
            )
            self._db.execute("COMMIT")
            return True
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    @_serialized
    def claim_next(
        self,
        *,
        now: datetime | None = None,
        lease_seconds: int = 30,
        department_ids: frozenset[str] | None = None,
    ) -> DepartmentTaskLease | None:
        current = now or datetime.now(UTC)
        if department_ids is not None and not department_ids:
            return None
        current_iso = self._iso(current)
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            self._db.execute(
                """
                UPDATE department_tasks
                SET status = 'expired', lease_until = NULL
                WHERE status IN ('queued','running') AND expires_at <= ?
                """,
                (current_iso,),
            )
            department_filter = ""
            parameters: tuple[Any, ...] = (current_iso, current_iso)
            if department_ids is not None:
                placeholders = ",".join("?" for _ in department_ids)
                department_filter = f" AND department_id IN ({placeholders})"
                parameters += tuple(sorted(department_ids))
            # Only "?" placeholders are interpolated; values are bound parameters.
            claim_sql = _CLAIM_SQL_HEAD + department_filter + _CLAIM_SQL_TAIL  # nosec B608
            row = self._db.execute(
                claim_sql,
                parameters,
            ).fetchone()
            if row is None:
                self._db.execute("COMMIT")
                return None
            task_id, body, attempts, expires_at = row
            lease_token = attempts + 1
            lease_until = (
                min(
                    current + timedelta(seconds=lease_seconds),
                    datetime.fromisoformat(expires_at),
                )
                .astimezone(UTC)
                .isoformat()
            )
            self._db.execute(
                """
                UPDATE department_tasks
                SET status = 'running', attempts = attempts + 1, lease_until = ?
                WHERE task_id = ?
                """,
                (lease_until, task_id),
            )
            self._db.execute("COMMIT")
        except Exception:
            self._db.execute("ROLLBACK")
            raise
        data = self._load_json(body)
        data["status"] = TaskStatus.RUNNING.value
        return DepartmentTaskLease(
            envelope=RoutedTaskEnvelope.model_validate(data),
            lease_token=lease_token,
        )

    @_serialized
    def renew_lease(
        self,
        task_id: str,
        *,
        lease_token: int,
        lease_seconds: int = 30,
        now: datetime | None = None,
    ) -> datetime:
        """Extend a live lease without changing its fencing token."""
        if not 1 <= lease_seconds <= 3600:
            raise ValueError("lease_seconds must be between 1 and 3600")
        current = now or datetime.now(UTC)
        current_iso = self._iso(current)
        row = self._db.execute(
            """
            SELECT lease_until, expires_at FROM department_tasks
            WHERE task_id = ? AND status = 'running' AND attempts = ?
              AND lease_until > ? AND expires_at > ?
            """,
            (task_id, lease_token, current_iso, current_iso),
        ).fetchone()
        if row is None:
            raise ValueError("task lease is stale, expired, or not active")
        previous_until = datetime.fromisoformat(row[0])
        new_until = min(
            current + timedelta(seconds=lease_seconds),
            datetime.fromisoformat(row[1]),
        ).astimezone(UTC)
        if new_until <= previous_until:
            raise ValueError("lease renewal would not extend the current lease")
        cursor = self._db.execute(
            """
            UPDATE department_tasks SET lease_until = ?
            WHERE task_id = ? AND status = 'running' AND attempts = ?
              AND lease_until = ? AND lease_until > ? AND expires_at > ?
            """,
            (
                self._iso(new_until),
                task_id,
                lease_token,
                row[0],
                current_iso,
                current_iso,
            ),
        )
        if cursor.rowcount != 1:
            raise ValueError("task lease changed before renewal")
        return new_until

    @_serialized
    def get_department_output(
        self, department_id: str, output_scope: str, record_id: str
    ) -> dict[str, Any] | None:
        """Read one committed department output for audit and downstream review."""
        row = self._db.execute(
            """
            SELECT department_id, output_scope, record_id, principal_id,
                   credential_id, payload_json, created_at
            FROM department_outputs
            WHERE department_id = ? AND output_scope = ? AND record_id = ?
            """,
            (department_id, output_scope, record_id),
        ).fetchone()
        if row is None:
            return None
        return {
            "department_id": row[0],
            "output_scope": row[1],
            "record_id": row[2],
            "principal_id": row[3],
            "credential_id": row[4],
            "payload": self._load_json(row[5]),
            "created_at": row[6],
        }

    @_serialized
    def complete_with_output(
        self,
        task_id: str,
        output: PreparedDepartmentOutput,
        *,
        lease_token: int,
        now: datetime | None = None,
    ) -> None:
        """Atomically persist an authorized result and complete its live task lease."""
        if output.record_id != task_id:
            raise ValueError("department output record ID must match its task ID")
        current = now or datetime.now(UTC)
        current_iso = self._iso(current)
        created_iso = self._iso(output.created_at)
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                """
                SELECT department_id, status, attempts, lease_until, expires_at
                FROM department_tasks WHERE task_id = ?
                """,
                (task_id,),
            ).fetchone()
            if (
                row is None
                or row[0] != output.department_id
                or row[1] != TaskStatus.RUNNING.value
                or row[2] != lease_token
                or row[3] is None
                or row[3] <= current_iso
                or row[4] <= current_iso
            ):
                raise ValueError(
                    "task lease is stale, expired, or does not own this department output"
                )

            existing = self._db.execute(
                """
                SELECT payload_json FROM department_outputs
                WHERE department_id = ? AND output_scope = ? AND record_id = ?
                """,
                (output.department_id, output.output_scope, output.record_id),
            ).fetchone()
            if existing is not None and existing[0] != output.payload_json:
                raise ValueError("department output ID already exists with different content")
            if existing is None:
                self._db.execute(
                    """
                    INSERT INTO department_outputs (
                        department_id, output_scope, record_id, principal_id,
                        credential_id, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        output.department_id,
                        output.output_scope,
                        output.record_id,
                        output.principal_id,
                        output.credential_id,
                        output.payload_json,
                        created_iso,
                    ),
                )
            cursor = self._db.execute(
                """
                UPDATE department_tasks
                SET status = 'completed', result_json = ?,
                    lease_until = NULL, last_error = NULL
                WHERE task_id = ? AND status = 'running'
                  AND attempts = ? AND lease_until > ? AND expires_at > ?
                """,
                (
                    output.payload_json,
                    task_id,
                    lease_token,
                    current_iso,
                    current_iso,
                ),
            )
            if cursor.rowcount != 1:
                raise ValueError("task lease changed before output commit")
            self._db.execute("COMMIT")
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    @_serialized
    def complete(
        self,
        task_id: str,
        result: dict[str, Any],
        *,
        lease_token: int,
        now: datetime | None = None,
    ) -> None:
        result_json = self._json(result)
        current_iso = self._iso(now or datetime.now(UTC))
        cursor = self._db.execute(
            """
            UPDATE department_tasks
            SET status = 'completed', result_json = ?, lease_until = NULL, last_error = NULL
            WHERE task_id = ? AND status = 'running' AND attempts = ? AND lease_until > ?
            """,
            (result_json, task_id, lease_token, current_iso),
        )
        if cursor.rowcount != 1:
            raise ValueError("task is not currently leased for completion")

    @_serialized
    def fail(
        self,
        task_id: str,
        error: str,
        *,
        retry: bool = True,
        max_attempts: int = 3,
        lease_token: int,
        now: datetime | None = None,
    ) -> TaskStatus:
        current_iso = self._iso(now or datetime.now(UTC))
        if not error.strip():
            raise ValueError("error must be non-empty")
        if not 1 <= max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        self._db.execute("BEGIN IMMEDIATE")
        try:
            row = self._db.execute(
                "SELECT attempts, status FROM department_tasks WHERE task_id = ?",
                (task_id,),
            ).fetchone()
            if row is None or row[1] != TaskStatus.RUNNING.value or row[0] != lease_token:
                raise ValueError("task lease is stale or not currently active")
            attempts = row[0]
            next_status = (
                TaskStatus.QUEUED if retry and attempts < max_attempts else TaskStatus.FAILED
            )
            cursor = self._db.execute(
                """
                UPDATE department_tasks
                SET status = ?, lease_until = NULL, last_error = ?
                WHERE task_id = ? AND attempts = ? AND lease_until > ?
                """,
                (next_status.value, error[:2000], task_id, lease_token, current_iso),
            )
            if cursor.rowcount != 1:
                raise ValueError("task lease expired before failure could be recorded")
            self._db.execute("COMMIT")
            return next_status
        except Exception:
            self._db.execute("ROLLBACK")
            raise

    @_serialized
    def get(self, task_id: str) -> dict[str, Any] | None:
        row = self._db.execute(
            """
            SELECT task_id, correlation_id, department_id, schema_version, status,
                   attempts, lease_until, result_json, last_error, created_at, expires_at
            FROM department_tasks WHERE task_id = ?
            """,
            (task_id,),
        ).fetchone()
        if row is None:
            return None
        keys = (
            "task_id",
            "correlation_id",
            "department_id",
            "schema_version",
            "status",
            "attempts",
            "lease_until",
            "result_json",
            "last_error",
            "created_at",
            "expires_at",
        )
        item = dict(zip(keys, row, strict=True))
        if item["result_json"] is not None:
            item["result"] = self._load_json(item.pop("result_json"))
        else:
            item.pop("result_json")
        return item

    @_serialized
    def record_worker_heartbeat(
        self,
        worker_id: str,
        department_ids: frozenset[str],
        *,
        status: str = "running",
        last_error: str | None = None,
        now: datetime | None = None,
    ) -> None:
        """Persist a worker's current liveness and the departments it can serve."""
        if not worker_id.strip():
            raise ValueError("worker_id must be non-empty")
        if not department_ids or any(not item.strip() for item in department_ids):
            raise ValueError("department_ids must contain non-empty identifiers")
        if status not in {"running", "stopped", "degraded"}:
            raise ValueError("invalid worker heartbeat status")
        self._db.execute(
            """
            INSERT INTO department_worker_heartbeats (
                worker_id, department_ids_json, status, last_heartbeat_at, last_error
            ) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(worker_id) DO UPDATE SET
                department_ids_json = excluded.department_ids_json,
                status = excluded.status,
                last_heartbeat_at = excluded.last_heartbeat_at,
                last_error = excluded.last_error
            """,
            (
                worker_id,
                self._json(sorted(department_ids)),
                status,
                self._iso(now or datetime.now(UTC)),
                last_error[:2000] if last_error else None,
            ),
        )

    @_serialized
    def get_worker_heartbeats(self) -> list[dict[str, Any]]:
        """Return persisted worker liveness snapshots, newest first."""
        rows = self._db.execute(
            """
            SELECT worker_id, department_ids_json, status, last_heartbeat_at, last_error
            FROM department_worker_heartbeats
            ORDER BY last_heartbeat_at DESC, worker_id
            """
        ).fetchall()
        return [
            {
                "worker_id": worker_id,
                "department_ids": self._load_json(department_ids),
                "status": status,
                "last_heartbeat_at": last_heartbeat_at,
                "last_error": last_error,
            }
            for worker_id, department_ids, status, last_heartbeat_at, last_error in rows
        ]

    @_serialized
    def close(self) -> None:
        self._db.close()
