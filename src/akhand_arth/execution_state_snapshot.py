"""Versioned execution-safety snapshot assembled from durable SQLite stores."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from .market_data_circuit_breaker import BreakerState, SQLiteCircuitBreakerStore
from .protective_checkpoint import SQLiteProtectiveCheckpoint


@dataclass(frozen=True)
class ExecutionStateSnapshot:
    breaker_state: BreakerState
    breaker_version: int
    recovery_ready: bool
    recovery_version: int
    observed_at: datetime


class SQLiteExecutionStateProvider:
    """Read breaker and protective recovery state on every call."""

    def __init__(
        self,
        breaker_store: SQLiteCircuitBreakerStore,
        checkpoint_store: SQLiteProtectiveCheckpoint,
        clock: Callable[[], datetime] = lambda: datetime.now(timezone.utc),
    ) -> None:
        self._breaker_store = breaker_store
        self._checkpoint_store = checkpoint_store
        self._clock = clock

    def __call__(self) -> ExecutionStateSnapshot:
        breaker = self._breaker_store.load()
        checkpoint = self._checkpoint_store.status()
        if breaker is None:
            breaker_state, breaker_version = BreakerState.UNKNOWN, 0
        else:
            snapshot, breaker_version = breaker
            breaker_state = snapshot.state
        if checkpoint is None:
            recovery_ready, recovery_version = False, 0
        else:
            recovery_ready, recovery_version = checkpoint
        observed_at = self._clock()
        if observed_at.tzinfo is None or observed_at.utcoffset() is None:
            raise ValueError("execution-state clock must return an aware timestamp")
        return ExecutionStateSnapshot(
            breaker_state=breaker_state,
            breaker_version=breaker_version,
            recovery_ready=recovery_ready,
            recovery_version=recovery_version,
            observed_at=observed_at,
        )
