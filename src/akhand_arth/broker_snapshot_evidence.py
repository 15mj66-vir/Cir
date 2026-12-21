"""Durable evidence storage for authoritative broker order snapshots."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

from akhand_arth.broker_order_lifecycle import NormalizedOrder, OrderStatus


@dataclass(frozen=True)
class BrokerSnapshotEvidence:
    evidence_id: str
    source: str
    observed_at: datetime
    stream_id: str | None
    sequence: int | None
    snapshot_digest: str
    order_count: int


class SQLiteBrokerSnapshotEvidenceStore:
    """Append-only snapshot evidence with a SHA-256 digest and provenance metadata."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        with sqlite3.connect(self.database_path, timeout=10) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS broker_snapshot_evidence (
                    evidence_id TEXT PRIMARY KEY,
                    source TEXT NOT NULL,
                    observed_at TEXT NOT NULL,
                    stream_id TEXT,
                    sequence INTEGER,
                    snapshot_json TEXT NOT NULL,
                    snapshot_digest TEXT NOT NULL,
                    order_count INTEGER NOT NULL CHECK(order_count >= 0)
                )"""
            )

    @staticmethod
    def _aware(value: datetime) -> None:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("snapshot timestamp must be timezone-aware")

    @staticmethod
    def _serialize(orders: Iterable[NormalizedOrder]) -> tuple[str, int]:
        values = []
        seen: set[str] = set()
        for order in orders:
            if order.client_order_id in seen:
                raise ValueError("snapshot contains duplicate client order IDs")
            seen.add(order.client_order_id)
            value = asdict(order)
            value["status"] = order.status.value
            value["last_event_at"] = (
                order.last_event_at.isoformat() if order.last_event_at else None
            )
            values.append(value)
        values.sort(key=lambda item: item["client_order_id"])
        payload = json.dumps(values, sort_keys=True, separators=(",", ":"))
        return payload, len(values)

    def persist(
        self,
        *,
        evidence_id: str,
        source: str,
        observed_at: datetime,
        orders: Iterable[NormalizedOrder],
        stream_id: str | None = None,
        sequence: int | None = None,
    ) -> BrokerSnapshotEvidence:
        self._aware(observed_at)
        if not evidence_id.strip() or not source.strip():
            raise ValueError("evidence ID and source are required")
        if (stream_id is None) != (sequence is None):
            raise ValueError("stream ID and sequence must be supplied together")
        if stream_id is not None and (
            not stream_id.strip()
            or isinstance(sequence, bool)
            or not isinstance(sequence, int)
            or sequence < 0
        ):
            raise ValueError("stream checkpoint is invalid")
        payload, count = self._serialize(orders)
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        try:
            with sqlite3.connect(self.database_path, timeout=10) as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(
                    """INSERT INTO broker_snapshot_evidence
                    (evidence_id, source, observed_at, stream_id, sequence,
                     snapshot_json, snapshot_digest, order_count)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                    (
                        evidence_id,
                        source,
                        observed_at.isoformat(),
                        stream_id,
                        sequence,
                        payload,
                        digest,
                        count,
                    ),
                )
        except sqlite3.IntegrityError as exc:
            raise ValueError("snapshot evidence ID already exists") from exc
        return BrokerSnapshotEvidence(
            evidence_id, source, observed_at, stream_id, sequence, digest, count
        )


    def get_verified_orders(self, evidence_id: str) -> tuple[NormalizedOrder, ...]:
        """Return the persisted snapshot only after rechecking its digest and count."""
        with sqlite3.connect(self.database_path, timeout=10) as db:
            row = db.execute(
                "SELECT snapshot_json FROM broker_snapshot_evidence WHERE evidence_id=?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            raise ValueError("snapshot evidence not found")
        payload = row[0]
        # Reuse the full evidence verification before decoding any order fields.
        self.get_verified(evidence_id)
        values = json.loads(payload)
        orders = []
        for value in values:
            value["status"] = OrderStatus(value["status"])
            value["last_event_at"] = (
                datetime.fromisoformat(value["last_event_at"])
                if value["last_event_at"] else None
            )
            orders.append(NormalizedOrder(**value))
        return tuple(orders)

    def get_verified(self, evidence_id: str) -> BrokerSnapshotEvidence:
        with sqlite3.connect(self.database_path, timeout=10) as db:
            row = db.execute(
                """SELECT source, observed_at, stream_id, sequence,
                          snapshot_json, snapshot_digest, order_count
                   FROM broker_snapshot_evidence WHERE evidence_id=?""",
                (evidence_id,),
            ).fetchone()
        if row is None:
            raise ValueError("snapshot evidence not found")
        source, observed, stream_id, sequence, payload, digest, count = row
        actual = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        if actual != digest:
            raise ValueError("snapshot evidence digest verification failed")
        values = json.loads(payload)
        if len(values) != count:
            raise ValueError("snapshot evidence order count mismatch")
        return BrokerSnapshotEvidence(
            evidence_id,
            source,
            datetime.fromisoformat(observed),
            stream_id,
            sequence,
            digest,
            count,
        )
