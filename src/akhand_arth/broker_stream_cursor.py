"""Durable broker stream sequence cursor with fail-closed gap detection."""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime


class BrokerStreamSequenceError(RuntimeError):
    """A broker stream cursor is missing, stale, duplicated, or has a gap."""


@dataclass(frozen=True)
class BrokerStreamCursor:
    stream_id: str
    last_sequence: int
    updated_at: datetime


class SQLiteBrokerStreamCursorStore:
    """Persist per-stream sequence positions; gaps never advance the cursor."""

    def __init__(self, database_path: str) -> None:
        self.database_path = str(database_path)
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_stream_cursor (
                    stream_id TEXT PRIMARY KEY,
                    last_sequence INTEGER NOT NULL CHECK(last_sequence >= 0),
                    updated_at TEXT NOT NULL
                )"""
            )

    def initialize(
        self, stream_id: str, *, sequence: int, observed_at: datetime
    ) -> BrokerStreamCursor:
        self._validate(stream_id, sequence, observed_at)
        if sequence < 0:
            raise BrokerStreamSequenceError("sequence must be non-negative")
        try:
            with sqlite3.connect(self.database_path, timeout=10) as db:
                db.execute(
                    "INSERT INTO broker_stream_cursor VALUES (?, ?, ?)",
                    (stream_id, sequence, observed_at.isoformat()),
                )
        except sqlite3.IntegrityError as exc:
            raise BrokerStreamSequenceError("stream cursor already initialized") from exc
        return BrokerStreamCursor(stream_id, sequence, observed_at)

    def advance(
        self, stream_id: str, *, sequence: int, observed_at: datetime
    ) -> BrokerStreamCursor:
        self._validate(stream_id, sequence, observed_at)
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT last_sequence FROM broker_stream_cursor WHERE stream_id=?",
                (stream_id,),
            ).fetchone()
            if row is None:
                raise BrokerStreamSequenceError("stream cursor is not initialized")
            expected = row[0] + 1
            if sequence != expected:
                kind = "duplicate or stale" if sequence <= row[0] else "sequence gap"
                raise BrokerStreamSequenceError(
                    f"{kind}: expected sequence {expected}, received {sequence}"
                )
            db.execute(
                "UPDATE broker_stream_cursor SET last_sequence=?, updated_at=? "
                "WHERE stream_id=?",
                (sequence, observed_at.isoformat(), stream_id),
            )
        return BrokerStreamCursor(stream_id, sequence, observed_at)

    def get(self, stream_id: str) -> BrokerStreamCursor:
        with sqlite3.connect(self.database_path, timeout=10) as db:
            row = db.execute(
                "SELECT last_sequence, updated_at FROM broker_stream_cursor "
                "WHERE stream_id=?",
                (stream_id,),
            ).fetchone()
        if row is None:
            raise BrokerStreamSequenceError("stream cursor is not initialized")
        return BrokerStreamCursor(stream_id, row[0], datetime.fromisoformat(row[1]))

    @staticmethod
    def _validate(stream_id: str, sequence: int, observed_at: datetime) -> None:
        if not stream_id.strip():
            raise BrokerStreamSequenceError("stream ID is required")
        if isinstance(sequence, bool) or not isinstance(sequence, int):
            raise BrokerStreamSequenceError("sequence must be an integer")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise BrokerStreamSequenceError("timestamp must be timezone-aware")
