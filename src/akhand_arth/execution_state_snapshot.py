"""Atomic read model for durable execution safety state."""
from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from .market_data_circuit_breaker import BreakerState, SQLiteCircuitBreakerStore
from .protective_checkpoint import SQLiteProtectiveCheckpoint


@dataclass(frozen=True, slots=True)
class ExecutionStateSnapshot:
    breaker_state: BreakerState
    breaker_reason: str
    breaker_changed_at: datetime
    breaker_version: int
    recovery_ready: bool
    recovery_checked_at: datetime
    recovery_version: int


class SQLiteExecutionStateProvider:
    """Read both safety tables inside one SQLite snapshot transaction."""

    def __init__(
        self,
        *,
        breaker_store: SQLiteCircuitBreakerStore,
        checkpoint_store: SQLiteProtectiveCheckpoint,
        clock: Callable[[], datetime],
    ) -> None:
        if Path(breaker_store.database).resolve() != Path(checkpoint_store.database).resolve():
            raise ValueError("safety stores must share one SQLite database")
        self.database = breaker_store.database
        self.clock = clock

    def __call__(self) -> ExecutionStateSnapshot:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("execution-state clock must be timezone-aware")
        db = sqlite3.connect(self.database, timeout=10, isolation_level=None)
        try:
            db.execute("PRAGMA busy_timeout=10000")
            db.execute("BEGIN")
            breaker_rows = db.execute(
                "SELECT state, reason, changed_at, version FROM market_breaker WHERE id = 1"
            ).fetchall()
            checkpoint_rows = db.execute(
                """SELECT checked_at, outcome, version FROM protective_checkpoint
                   ORDER BY version DESC LIMIT 1"""
            ).fetchall()
            if len(breaker_rows) != 1 or len(checkpoint_rows) != 1:
                raise ValueError("execution safety state is incomplete; recovery must fail closed")
            state, reason, changed_text, breaker_version = breaker_rows[0]
            checked_text, outcome, recovery_version = checkpoint_rows[0]
            try:
                breaker_state = BreakerState(state)
                changed_at = datetime.fromisoformat(changed_text)
                checked_at = datetime.fromisoformat(checked_text)
                if (
                    changed_at.tzinfo is None or changed_at.utcoffset() is None
                    or checked_at.tzinfo is None or checked_at.utcoffset() is None
                    or not reason or breaker_version < 1 or recovery_version < 1
                    or outcome not in {"OK", "DEGRADED"}
                ):
                    raise ValueError
            except (TypeError, ValueError) as exc:
                raise ValueError(
                    "corrupt execution safety state; recovery must fail closed"
                ) from exc
            db.commit()
            return ExecutionStateSnapshot(
                breaker_state=breaker_state,
                breaker_reason=reason,
                breaker_changed_at=changed_at,
                breaker_version=breaker_version,
                recovery_ready=outcome == "OK" and checked_at <= now,
                recovery_checked_at=checked_at,
                recovery_version=recovery_version,
            )
        except Exception:
            db.rollback()
            raise
        finally:
            db.close()
