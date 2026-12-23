"""Fail-closed department output authorization and durable publication."""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from threading import RLock
from typing import Protocol

from .department_credentials import WorkloadCredentialManager
from .department_identity import DepartmentAccessController


@dataclass(frozen=True, slots=True)
class PreparedDepartmentOutput:
    """Authenticated and authorized output awaiting an atomic task commit."""

    department_id: str
    output_scope: str
    record_id: str
    principal_id: str
    credential_id: str
    payload_json: str
    created_at: datetime


class DepartmentOutputSink(Protocol):
    """Storage contract used only after department output authorization."""

    def write(
        self,
        *,
        department_id: str,
        output_scope: str,
        record_id: str,
        principal_id: str,
        credential_id: str,
        payload_json: str,
        created_at: datetime,
    ) -> bool: ...


class SqliteDepartmentOutputStore:
    """Single-host, idempotent output ledger with immutable record identity."""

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

    def write(
        self,
        *,
        department_id: str,
        output_scope: str,
        record_id: str,
        principal_id: str,
        credential_id: str,
        payload_json: str,
        created_at: datetime,
    ) -> bool:
        """Insert once; identical retries are idempotent, conflicts are rejected."""
        if any(
            not value.strip()
            for value in (
                department_id,
                output_scope,
                record_id,
                principal_id,
                credential_id,
                payload_json,
            )
        ):
            raise ValueError("output identity and payload are required")
        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("output timestamp must be timezone-aware")
        timestamp = created_at.astimezone(UTC).isoformat()
        with self._lock:
            self._db.execute("BEGIN IMMEDIATE")
            try:
                row = self._db.execute(
                    """
                    SELECT payload_json FROM department_outputs
                    WHERE department_id = ? AND output_scope = ? AND record_id = ?
                    """,
                    (department_id, output_scope, record_id),
                ).fetchone()
                if row is not None:
                    if row[0] != payload_json:
                        raise ValueError(
                            "output record ID already exists with different content"
                        )
                    self._db.execute("COMMIT")
                    return False
                self._db.execute(
                    """
                    INSERT INTO department_outputs (
                        department_id, output_scope, record_id, principal_id,
                        credential_id, payload_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        department_id,
                        output_scope,
                        record_id,
                        principal_id,
                        credential_id,
                        payload_json,
                        timestamp,
                    ),
                )
                self._db.execute("COMMIT")
                return True
            except Exception:
                self._db.execute("ROLLBACK")
                raise

    def get(
        self, department_id: str, output_scope: str, record_id: str
    ) -> dict[str, object] | None:
        with self._lock:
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
            "payload": json.loads(row[5]),
            "created_at": row[6],
        }

    def close(self) -> None:
        with self._lock:
            self._db.close()


class ScopedDepartmentOutputAdapter:
    """Authenticate, authorize, validate, then publish a department result."""

    def __init__(
        self,
        access: DepartmentAccessController,
        credentials: WorkloadCredentialManager,
        sink: DepartmentOutputSink | None,
        *,
        max_payload_bytes: int = 262_144,
    ) -> None:
        if not 1 <= max_payload_bytes <= 1_048_576:
            raise ValueError("max_payload_bytes must be between 1 and 1048576")
        self._access = access
        self._credentials = credentials
        self._sink = sink
        self._max_payload_bytes = max_payload_bytes

    def prepare(
        self,
        *,
        workload_credential: str,
        principal_id: str,
        department_id: str,
        output_scope: str,
        record_id: str,
        payload: Mapping[str, object],
        now: datetime | None = None,
    ) -> PreparedDepartmentOutput:
        """Authenticate and authorize an output before a lease-guarded commit."""
        if not isinstance(payload, Mapping) or not payload:
            raise ValueError("output payload must be a non-empty object")
        if not record_id.strip():
            raise ValueError("output record ID is required")

        identity = self._credentials.authenticate(workload_credential)
        if identity.principal_id != principal_id:
            raise PermissionError(
                "workload credential does not identify the requested principal"
            )
        self._access.authorize_output(principal_id, department_id, output_scope)

        try:
            payload_json = json.dumps(
                dict(payload),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=True,
                allow_nan=False,
            )
        except (TypeError, ValueError) as exc:
            raise ValueError(
                "output payload must contain finite JSON values only"
            ) from exc
        if len(payload_json.encode("utf-8")) > self._max_payload_bytes:
            raise ValueError("output payload exceeds the configured size limit")

        created_at = now or datetime.now(UTC)
        if created_at.tzinfo is None or created_at.utcoffset() is None:
            raise ValueError("output timestamp must be timezone-aware")
        return PreparedDepartmentOutput(
            department_id=department_id,
            output_scope=output_scope,
            record_id=record_id,
            principal_id=principal_id,
            credential_id=identity.credential_id,
            payload_json=payload_json,
            created_at=created_at,
        )

    def publish(
        self,
        *,
        workload_credential: str,
        principal_id: str,
        department_id: str,
        output_scope: str,
        record_id: str,
        payload: Mapping[str, object],
        now: datetime | None = None,
    ) -> bool:
        """Persist an authorized output through the configured standalone sink."""
        if self._sink is None:
            raise RuntimeError("standalone output sink is not configured")
        prepared = self.prepare(
            workload_credential=workload_credential,
            principal_id=principal_id,
            department_id=department_id,
            output_scope=output_scope,
            record_id=record_id,
            payload=payload,
            now=now,
        )
        return self._sink.write(
            department_id=prepared.department_id,
            output_scope=prepared.output_scope,
            record_id=prepared.record_id,
            principal_id=prepared.principal_id,
            credential_id=prepared.credential_id,
            payload_json=prepared.payload_json,
            created_at=prepared.created_at,
        )
