"""Persistent paper equity snapshots with reconciliation-gated reporting."""
from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from .paper_accounting import PaperAccountingLedger, PaperAccountSnapshot


@dataclass(frozen=True)
class StoredEquitySnapshot:
    snapshot_id: str
    observed_at_utc: str
    cash_balance: float
    market_value: float
    total_equity: float
    realized_pnl: float
    unrealized_pnl: float
    reconciled: bool


class PaperEquityCurveStore:
    """Append-only SQLite equity snapshots, requiring a clean accounting audit."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = str(database_path)
        if self.database_path != ":memory:":
            Path(self.database_path).parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS paper_equity_snapshots (
                    snapshot_id TEXT PRIMARY KEY,
                    observed_at_utc TEXT NOT NULL UNIQUE,
                    cash_balance REAL NOT NULL,
                    market_value REAL NOT NULL,
                    total_equity REAL NOT NULL,
                    realized_pnl REAL NOT NULL,
                    unrealized_pnl REAL NOT NULL,
                    reconciled INTEGER NOT NULL CHECK(reconciled IN (0, 1))
                )"""
            )

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(
            self.database_path,
            timeout=10.0,
            isolation_level="IMMEDIATE",
        )
        db.row_factory = sqlite3.Row
        return db

    def capture(
        self,
        *,
        snapshot_id: str,
        observed_at: datetime,
        accounting: PaperAccountingLedger,
        marks: dict[str, float] | None = None,
    ) -> StoredEquitySnapshot:
        """Capture only after the source accounting journal reconciles."""
        if not snapshot_id.strip():
            raise ValueError("equity snapshot ID cannot be blank")
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("equity snapshot timestamp must be timezone-aware")
        audit = accounting.reconcile()
        if not audit.reconciled:
            raise ValueError(
                "accounting reconciliation failed; equity snapshot blocked: "
                + "; ".join(audit.errors)
            )
        account: PaperAccountSnapshot = accounting.snapshot(marks=marks)
        values = (
            account.cash_balance,
            account.market_value,
            account.total_equity,
            account.realized_pnl,
            account.unrealized_pnl,
        )
        if any(not math.isfinite(value) for value in values):
            raise ValueError("equity snapshot values must be finite")
        timestamp = observed_at.astimezone(UTC).isoformat()
        try:
            with self._connect() as db:
                db.execute(
                    """INSERT INTO paper_equity_snapshots
                    VALUES (?, ?, ?, ?, ?, ?, ?, 1)""",
                    (snapshot_id, timestamp, *values),
                )
                row = db.execute(
                    "SELECT * FROM paper_equity_snapshots WHERE snapshot_id = ?",
                    (snapshot_id,),
                ).fetchone()
        except sqlite3.IntegrityError as exc:
            raise ValueError("duplicate equity snapshot ID or timestamp") from exc
        return self._to_snapshot(row)

    def list_snapshots(self) -> tuple[StoredEquitySnapshot, ...]:
        with self._connect() as db:
            rows = db.execute(
                """SELECT * FROM paper_equity_snapshots
                ORDER BY observed_at_utc, snapshot_id"""
            ).fetchall()
        return tuple(self._to_snapshot(row) for row in rows)

    @staticmethod
    def _to_snapshot(row: sqlite3.Row) -> StoredEquitySnapshot:
        return StoredEquitySnapshot(
            snapshot_id=row["snapshot_id"],
            observed_at_utc=row["observed_at_utc"],
            cash_balance=row["cash_balance"],
            market_value=row["market_value"],
            total_equity=row["total_equity"],
            realized_pnl=row["realized_pnl"],
            unrealized_pnl=row["unrealized_pnl"],
            reconciled=bool(row["reconciled"]),
        )
