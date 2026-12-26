"""Tamper-evident audit trail joining paper approval, fill and accounting evidence.

The trail is an independent SQLite journal. It never submits broker orders.
Events are hash-chained; verification detects altered, removed or reordered rows.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import asdict, dataclass
from pathlib import Path

from .paper_accounting import PaperAccountingLedger
from .paper_execution import PaperSimulatedFill
from .paper_trade_approval import PaperTradeApprovalReceipt


@dataclass(frozen=True)
class PaperAuditVerification:
    valid: bool
    event_count: int
    last_hash: str
    errors: tuple[str, ...]


class PaperAuditTrail:
    """Append-only, hash-chained evidence journal for the paper workflow."""

    GENESIS = "0" * 64

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_audit_events (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    event_id TEXT NOT NULL UNIQUE,
                    event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL UNIQUE
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path, timeout=10.0, isolation_level="IMMEDIATE"
        )
        db.row_factory = sqlite3.Row
        return db

    @staticmethod
    def _canonical(payload: dict[str, object]) -> str:
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        )

    def append(self, event_id: str, event_type: str, payload: dict[str, object]) -> str:
        """Append one unique event and return its SHA-256 chain hash."""
        if not event_id.strip() or not event_type.strip():
            raise ValueError("audit event identity cannot be blank")
        payload_json = self._canonical(payload)
        with self._connect() as db:
            previous = db.execute(
                "SELECT event_hash FROM paper_audit_events ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = previous["event_hash"] if previous else self.GENESIS
            material = self._canonical(
                {
                    "event_id": event_id,
                    "event_type": event_type,
                    "payload_json": payload_json,
                    "previous_hash": previous_hash,
                }
            )
            event_hash = hashlib.sha256(material.encode("utf-8")).hexdigest()
            try:
                db.execute(
                    """INSERT INTO paper_audit_events
                    (event_id, event_type, payload_json, previous_hash, event_hash)
                    VALUES (?, ?, ?, ?, ?)""",
                    (event_id, event_type, payload_json, previous_hash, event_hash),
                )
            except sqlite3.IntegrityError as exc:
                raise ValueError("duplicate audit event ID or hash") from exc
        return event_hash

    def record_approval(self, receipt: PaperTradeApprovalReceipt) -> str:
        """Record a user's YES/NO receipt without implying execution."""
        if receipt.execution_mode != "paper_only" or receipt.executed:
            raise ValueError("only non-executed paper approval receipts are auditable")
        return self.append(
            f"approval:{receipt.request_id}",
            "APPROVAL",
            asdict(receipt),
        )

    def record_fill(self, fill: PaperSimulatedFill) -> str:
        """Record a simulated fill bound to the same approval and fingerprint."""
        if fill.execution_mode != "paper_only" or fill.live_order_submitted:
            raise ValueError("live fills cannot enter the paper audit trail")
        if not fill.fill_id or not fill.approval_request_id:
            raise ValueError("paper fill identity is incomplete")
        with self._connect() as db:
            row = db.execute(
                """SELECT payload_json FROM paper_audit_events
                WHERE event_id = ? AND event_type = 'APPROVAL'""",
                (f"approval:{fill.approval_request_id}",),
            ).fetchone()
        if row is None:
            raise ValueError("paper fill has no prior audited approval")
        approval = json.loads(row["payload_json"])
        if (
            approval.get("decision") != "YES"
            or not approval.get("authorized")
            or approval.get("executed")
            or approval.get("proposal_fingerprint") != fill.proposal_fingerprint
            or approval.get("asset") != fill.asset
        ):
            raise ValueError("paper fill does not match an audited YES approval")
        return self.append(f"fill:{fill.fill_id}", "PAPER_FILL", asdict(fill))

    def record_accounting_reconciliation(
        self, *, reconciliation_id: str, ledger: PaperAccountingLedger
    ) -> str:
        """Record a reconciliation result; reject the snapshot if it fails."""
        report = ledger.reconcile()
        if not report.reconciled:
            raise ValueError(
                "paper accounting reconciliation failed: " + "; ".join(report.errors)
            )
        return self.append(
            f"accounting:{reconciliation_id}",
            "ACCOUNTING_RECONCILIATION",
            asdict(report),
        )

    def verify(self) -> PaperAuditVerification:
        """Verify sequence continuity, canonical payloads and the full hash chain."""
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM paper_audit_events ORDER BY sequence"
            ).fetchall()
        errors: list[str] = []
        previous_hash = self.GENESIS
        expected_sequence = 1
        for row in rows:
            if row["sequence"] != expected_sequence:
                errors.append("audit sequence is not contiguous")
            try:
                payload = json.loads(row["payload_json"])
                canonical_payload = self._canonical(payload)
                material = self._canonical(
                    {
                        "event_id": row["event_id"],
                        "event_type": row["event_type"],
                        "payload_json": canonical_payload,
                        "previous_hash": previous_hash,
                    }
                )
            except (TypeError, ValueError, json.JSONDecodeError):
                errors.append(f"invalid audit payload at sequence {expected_sequence}")
                expected_sequence += 1
                previous_hash = row["event_hash"]
                continue
            calculated = hashlib.sha256(material.encode("utf-8")).hexdigest()
            if row["previous_hash"] != previous_hash:
                errors.append(f"broken previous hash at sequence {expected_sequence}")
            if row["event_hash"] != calculated:
                errors.append(f"event hash mismatch at sequence {expected_sequence}")
            previous_hash = row["event_hash"]
            expected_sequence += 1
        return PaperAuditVerification(
            valid=not errors,
            event_count=len(rows),
            last_hash=previous_hash,
            errors=tuple(errors),
        )
