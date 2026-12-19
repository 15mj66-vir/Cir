"""SQLite-backed, lease-based event outbox with at-least-once subscriber delivery.

This provides durable local persistence across process restarts. It is not a
distributed message broker; SQLite file locking and callback leases coordinate
local workers, while subscriber callbacks must remain idempotent.
"""
from __future__ import annotations

import sqlite3
import threading
from collections.abc import Callable
from collections import defaultdict
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from .contracts import utc_now
from .event_bus import DeliveryFailure, DispatchResult, EventEnvelope


Subscriber = Callable[[EventEnvelope], None]


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("event bus timestamps must be timezone-aware")
    return value.astimezone(UTC).isoformat()


class SqliteEventBus:
    """Durable event/outbox store with bounded leases and at-least-once delivery."""

    def __init__(
        self,
        database_path: str | Path,
        *,
        clock: Callable[[], datetime] = utc_now,
        lease_seconds: float = 30.0,
    ) -> None:
        path = str(database_path)
        if not path or path == ":memory:":
            raise ValueError("a persistent SQLite database path is required")
        if not 0 < lease_seconds <= 3600:
            raise ValueError("lease_seconds must be in (0, 3600]")
        parent = Path(path).expanduser().resolve().parent
        if not parent.exists():
            raise ValueError("SQLite event database parent directory must exist")
        self._path = path
        self._clock = clock
        self._lease = timedelta(seconds=lease_seconds)
        self._worker_id = uuid4().hex
        self._lock = threading.RLock()
        self._subscribers: dict[str, dict[str, Subscriber]] = defaultdict(dict)
        self._initialize()

    def __repr__(self) -> str:
        return "SqliteEventBus(durable=True, callbacks=registered)"

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self._path, timeout=30.0, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys=ON")
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA busy_timeout=30000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            connection.execute("PRAGMA journal_mode=WAL")
            connection.execute("PRAGMA synchronous=FULL")
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    fingerprint TEXT NOT NULL,
                    event_json TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    expires_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS deliveries (
                    event_id TEXT NOT NULL REFERENCES events(event_id) ON DELETE CASCADE,
                    subscriber_id TEXT NOT NULL,
                    status TEXT NOT NULL
                        CHECK(status IN ('pending', 'inflight', 'delivered', 'dead')),
                    attempts INTEGER NOT NULL DEFAULT 0 CHECK(attempts >= 0),
                    lease_owner TEXT,
                    lease_until TEXT,
                    last_error TEXT,
                    PRIMARY KEY(event_id, subscriber_id)
                );
                CREATE INDEX IF NOT EXISTS idx_deliveries_pending
                    ON deliveries(status, lease_until, subscriber_id);
                CREATE INDEX IF NOT EXISTS idx_events_expiry
                    ON events(expires_at);
                """
            )

    def subscribe(
        self,
        event_type: str,
        subscriber_id: str,
        callback: Subscriber,
    ) -> tuple[DispatchResult, ...]:
        if not event_type or not subscriber_id or not callable(callback):
            raise ValueError("event type, subscriber ID and callable callback are required")
        with self._lock:
            callbacks = self._subscribers[event_type]
            if subscriber_id in callbacks:
                raise ValueError(f"duplicate subscriber: {subscriber_id}")
            callbacks[subscriber_id] = callback
        now = _utc_iso(self._clock())
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            connection.execute(
                """
                INSERT OR IGNORE INTO deliveries(event_id, subscriber_id, status)
                SELECT event_id, ?, 'pending'
                FROM events
                WHERE event_type=? AND expires_at>?
                """,
                (subscriber_id, event_type, now),
            )
            connection.commit()
        return self.drain(event_type=event_type)

    def publish(self, event: EventEnvelope) -> DispatchResult:
        now = self._clock()
        now_iso = _utc_iso(now)
        if event.expires_at <= now:
            raise ValueError("expired event rejected")
        with self._lock:
            subscriber_ids = tuple(self._subscribers.get(event.event_type, {}))
        duplicate = False
        with closing(self._connect()) as connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT fingerprint FROM events WHERE event_id=?",
                (event.event_id,),
            ).fetchone()
            if existing is not None:
                if existing["fingerprint"] != event.fingerprint:
                    connection.rollback()
                    raise ValueError("event ID reused with different content")
                duplicate = True
            else:
                connection.execute(
                    """
                    INSERT INTO events(
                        event_id, event_type, fingerprint, event_json, created_at, expires_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        event.event_id,
                        event.event_type,
                        event.fingerprint,
                        event.model_dump_json(),
                        _utc_iso(event.created_at),
                        _utc_iso(event.expires_at),
                    ),
                )
            for subscriber_id in subscriber_ids:
                connection.execute(
                    """
                    INSERT OR IGNORE INTO deliveries(event_id, subscriber_id, status)
                    VALUES (?, ?, 'pending')
                    """,
                    (event.event_id, subscriber_id),
                )
            connection.execute("DELETE FROM events WHERE expires_at<=?", (now_iso,))
            connection.commit()
        results = self.drain(event_id=event.event_id)
        if not results:
            return DispatchResult(event.event_id, (), (), duplicate=duplicate)
        result = results[0]
        return DispatchResult(
            result.event_id,
            result.delivered_to,
            result.failures,
            duplicate=duplicate,
        )

    def drain(
        self,
        *,
        event_id: str | None = None,
        event_type: str | None = None,
        max_deliveries: int = 1000,
    ) -> tuple[DispatchResult, ...]:
        if max_deliveries < 1:
            raise ValueError("max_deliveries must be positive")
        with self._lock:
            callbacks = {
                kind: dict(entries)
                for kind, entries in self._subscribers.items()
                if event_type is None or kind == event_type
            }
        outcomes: dict[str, dict[str, list[Any]]] = {}
        delivered_count = 0
        for kind, subscribers in callbacks.items():
            for subscriber_id, callback in subscribers.items():
                remaining = max_deliveries - delivered_count
                if remaining <= 0:
                    break
                now = self._clock()
                now_iso = _utc_iso(now)
                lease_until = _utc_iso(now + self._lease)
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    query = """
                        SELECT d.event_id, e.event_json, e.fingerprint
                        FROM deliveries AS d
                        JOIN events AS e ON e.event_id=d.event_id
                        WHERE e.event_type=?
                          AND d.subscriber_id=?
                          AND e.expires_at>?
                          AND (
                              d.status='pending'
                              OR (d.status='inflight' AND d.lease_until<=?)
                          )
                    """
                    params: list[Any] = [kind, subscriber_id, now_iso, now_iso]
                    if event_id is not None:
                        query += " AND d.event_id=?"
                        params.append(event_id)
                    query += " ORDER BY e.created_at LIMIT ?"
                    params.append(remaining)
                    rows = connection.execute(query, params).fetchall()
                    claimed: list[tuple[str, str, str]] = []
                    for row in rows:
                        changed = connection.execute(
                            """
                            UPDATE deliveries
                            SET status='inflight', attempts=attempts+1,
                                lease_owner=?, lease_until=?
                            WHERE event_id=? AND subscriber_id=?
                              AND (
                                  status='pending'
                                  OR (status='inflight' AND lease_until<=?)
                              )
                            """,
                            (
                                self._worker_id,
                                lease_until,
                                row["event_id"],
                                subscriber_id,
                                now_iso,
                            ),
                        ).rowcount
                        if changed == 1:
                            claimed.append((row["event_id"], row["event_json"], row["fingerprint"]))
                    connection.commit()

                for claimed_id, event_json, expected_fingerprint in claimed:
                    bucket = outcomes.setdefault(
                        claimed_id, {"delivered": [], "failures": []}
                    )
                    try:
                        envelope = EventEnvelope.model_validate_json(event_json)
                        if envelope.fingerprint != expected_fingerprint:
                            raise ValueError("persisted event fingerprint mismatch")
                    except Exception:
                        error = "invalid persisted event or fingerprint mismatch"
                        with closing(self._connect()) as connection:
                            connection.execute(
                                """
                                UPDATE deliveries
                                SET status='dead', lease_owner=NULL,
                                    lease_until=NULL, last_error=?
                                WHERE event_id=? AND subscriber_id=? AND lease_owner=?
                                """,
                                (error, claimed_id, subscriber_id, self._worker_id),
                            )
                        bucket["failures"].append(DeliveryFailure(subscriber_id, error))
                        delivered_count += 1
                        continue

                    try:
                        callback(envelope)
                    except Exception as exc:
                        error = type(exc).__name__
                        with closing(self._connect()) as connection:
                            connection.execute(
                                """
                                UPDATE deliveries
                                SET status='pending', lease_owner=NULL,
                                    lease_until=NULL, last_error=?
                                WHERE event_id=? AND subscriber_id=? AND lease_owner=?
                                """,
                                (error, claimed_id, subscriber_id, self._worker_id),
                            )
                        bucket["failures"].append(DeliveryFailure(subscriber_id, error))
                    else:
                        with closing(self._connect()) as connection:
                            connection.execute(
                                """
                                UPDATE deliveries
                                SET status='delivered', lease_owner=NULL,
                                    lease_until=NULL, last_error=NULL
                                WHERE event_id=? AND subscriber_id=? AND lease_owner=?
                                """,
                                (claimed_id, subscriber_id, self._worker_id),
                            )
                        bucket["delivered"].append(subscriber_id)
                    delivered_count += 1

        return tuple(
            DispatchResult(
                key,
                tuple(value["delivered"]),
                tuple(value["failures"]),
            )
            for key, value in outcomes.items()
        )

    def pending_count(self, event_id: str | None = None) -> int:
        query = "SELECT COUNT(*) FROM deliveries WHERE status IN ('pending', 'inflight')"
        params: tuple[Any, ...] = ()
        if event_id is not None:
            query += " AND event_id=?"
            params = (event_id,)
        with closing(self._connect()) as connection:
            return int(connection.execute(query, params).fetchone()[0])

    def purge_expired(self) -> int:
        now = _utc_iso(self._clock())
        with closing(self._connect()) as connection:
            cursor = connection.execute("DELETE FROM events WHERE expires_at<=?", (now,))
            return int(cursor.rowcount)
