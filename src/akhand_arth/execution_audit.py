"""Append-only, hash-chained audit events for paper execution decisions.

This is tamper-evident local evidence, not a signed identity system or WORM storage.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime
from pathlib import Path
from uuid import uuid4


class ExecutionAuditError(RuntimeError):
    """Raised when audit input or chain integrity is invalid."""


class SQLiteExecutionAudit:
    GENESIS = "0" * 64

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path == ":memory:":
            raise ExecutionAuditError("audit chain requires a file-backed database")
        Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS execution_audit_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    occurred_at TEXT NOT NULL,
                    event_type TEXT NOT NULL,
                    proposal_id TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _digest(record: dict) -> str:
        encoded = json.dumps(record, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


    @classmethod
    def append_in_transaction(
        cls,
        db: sqlite3.Connection,
        *,
        occurred_at: datetime,
        event_type: str,
        proposal_id: str,
        payload: dict,
    ) -> str:
        """Append an event using the caller's already-open SQLite transaction."""
        if occurred_at.tzinfo is None:
            raise ExecutionAuditError("timezone-aware audit timestamps are required")
        if not event_type.strip() or not proposal_id.strip():
            raise ExecutionAuditError("event_type and proposal_id are required")
        try:
            payload_json = json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
        except (TypeError, ValueError) as exc:
            raise ExecutionAuditError("audit payload must be JSON serializable") from exc
        previous = db.execute(
            "SELECT event_hash FROM execution_audit_events ORDER BY sequence DESC LIMIT 1"
        ).fetchone()
        previous_hash = previous["event_hash"] if previous else cls.GENESIS
        event_id = str(uuid4())
        body = {
            "event_id": event_id,
            "occurred_at": occurred_at.isoformat(),
            "event_type": event_type,
            "proposal_id": proposal_id,
            "payload_json": payload_json,
            "previous_hash": previous_hash,
        }
        event_hash = cls._digest(body)
        db.execute(
            """INSERT INTO execution_audit_events
            (event_id, occurred_at, event_type, proposal_id, payload_json,
             previous_hash, event_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (event_id, body["occurred_at"], event_type, proposal_id,
             payload_json, previous_hash, event_hash),
        )
        return event_hash

    def append(
        self,
        *,
        occurred_at: datetime,
        event_type: str,
        proposal_id: str,
        payload: dict,
    ) -> str:
        if occurred_at.tzinfo is None:
            raise ExecutionAuditError("timezone-aware audit timestamps are required")
        if not event_type.strip() or not proposal_id.strip():
            raise ExecutionAuditError("event_type and proposal_id are required")
        try:
            payload_json = json.dumps(
                payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
            )
        except (TypeError, ValueError) as exc:
            raise ExecutionAuditError("audit payload must be JSON serializable") from exc
        event_id = str(uuid4())
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            previous = db.execute(
                "SELECT event_hash FROM execution_audit_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else self.GENESIS
            body = {
                "event_id": event_id,
                "occurred_at": occurred_at.isoformat(),
                "event_type": event_type,
                "proposal_id": proposal_id,
                "payload_json": payload_json,
                "previous_hash": previous_hash,
            }
            event_hash = self._digest(body)
            db.execute(
                """INSERT INTO execution_audit_events
                (event_id, occurred_at, event_type, proposal_id, payload_json,
                 previous_hash, event_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (event_id, body["occurred_at"], event_type, proposal_id,
                 payload_json, previous_hash, event_hash),
            )
        return event_hash

    def verify(self) -> bool:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM execution_audit_events ORDER BY sequence"
            ).fetchall()
        previous_hash = self.GENESIS
        for row in rows:
            if row["previous_hash"] != previous_hash:
                return False
            body = {
                "event_id": row["event_id"],
                "occurred_at": row["occurred_at"],
                "event_type": row["event_type"],
                "proposal_id": row["proposal_id"],
                "payload_json": row["payload_json"],
                "previous_hash": row["previous_hash"],
            }
            calculated = self._digest(body)
            if calculated != row["event_hash"]:
                return False
            previous_hash = row["event_hash"]
        return True

    def list_events(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT sequence,event_id,occurred_at,event_type,proposal_id,
                payload_json,previous_hash,event_hash
                FROM execution_audit_events ORDER BY sequence"""
            ).fetchall()
        return [
            {**dict(row), "payload": json.loads(row["payload_json"])}
            for row in rows
        ]
