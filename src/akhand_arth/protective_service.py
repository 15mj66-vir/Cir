"""Supervised periodic runner for paper protective monitoring; no broker actions."""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Event

from akhand_arth.feed_health import FeedHealth, FeedStatus
from akhand_arth.market_data_circuit_breaker import MarketDataCircuitBreaker
from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint
from akhand_arth.protective_monitor import (
    PaperProtectiveMonitor,
    ProtectiveMark,
    ProtectiveMonitorReport,
)
from akhand_arth.recovery_consistency import RecoveryConsistencyReport


class ProtectiveServiceError(RuntimeError):
    "Raised when the supervised protective service cannot safely run."


@dataclass(frozen=True)
class ProtectiveCycle:
    checked_at: datetime
    outcome: str
    reason: str
    report: ProtectiveMonitorReport | None
    simulated: bool = True


class PaperProtectiveService:
    """Paper monitor with optional durable restart recovery checkpoint."""

    def __init__(
        self,
        *,
        monitor: PaperProtectiveMonitor,
        breaker: MarketDataCircuitBreaker,
        mark_provider: Callable[[], Iterable[ProtectiveMark]],
        health_provider: Callable[[], FeedHealth],
        clock: Callable[[], datetime],
        interval: timedelta = timedelta(seconds=1),
        max_health_age: timedelta = timedelta(seconds=2),
        checkpoint: SQLiteProtectiveCheckpoint | None = None,
        recovery_cycles_required: int = 2,
        recovery_check: Callable[[], RecoveryConsistencyReport] | None = None,
    ):
        if interval.total_seconds() <= 0 or max_health_age.total_seconds() <= 0:
            raise ProtectiveServiceError("interval and max_health_age must be positive")
        if recovery_cycles_required < 1:
            raise ProtectiveServiceError("recovery_cycles_required must be positive")
        self.monitor, self.breaker = monitor, breaker
        self.mark_provider, self.health_provider, self.clock = mark_provider, health_provider, clock
        self.interval, self.max_health_age = interval, max_health_age
        self.checkpoint, self.recovery_cycles_required = checkpoint, recovery_cycles_required
        self.recovery_check = recovery_check

    def _record(self, now: datetime, outcome: str):
        if self.checkpoint is None:
            return None
        return self.checkpoint.record(
            checked_at=now,
            outcome=outcome,
            recovery_cycles_required=self.recovery_cycles_required,
            max_gap=self.interval * 5,
        )

    def run_cycle(self) -> ProtectiveCycle:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ProtectiveServiceError("service clock must return timezone-aware datetime")
        try:
            health = self.health_provider()
            self.breaker.observe(health)
            if health.status is not FeedStatus.HEALTHY:
                self._record(now, "BLOCKED")
                return ProtectiveCycle(now, "BLOCKED", "market feed is not HEALTHY", None)
            age = now - health.checked_at
            if age < timedelta(0) or age > self.max_health_age:
                self.breaker.observe(
                    FeedHealth(
                        feed_name=health.feed_name,
                        status=FeedStatus.DOWN,
                        last_message_at=health.last_message_at,
                        last_sequence=health.last_sequence,
                        checked_at=now,
                        reason="feed health evidence is stale or future-dated",
                    )
                )
                self._record(now, "BLOCKED")
                return ProtectiveCycle(
                    now,
                    "BLOCKED",
                    "feed health evidence is stale or future-dated",
                    None,
                )
            recovery = self._record(now, "OK")
            if recovery is not None and recovery.recovery_required:
                return ProtectiveCycle(
                    now,
                    "RECOVERING",
                    f"healthy recovery cycle {recovery.consecutive_healthy_cycles}/"
                    f"{self.recovery_cycles_required}; positions not processed",
                    None,
                )
            if self.recovery_check is not None:
                consistency = self.recovery_check()
                if not consistency.ready:
                    self.breaker.observe(
                        FeedHealth(
                            feed_name="recovery-consistency",
                            status=FeedStatus.DOWN,
                            last_message_at=None,
                            last_sequence=None,
                            checked_at=now,
                            reason="durable recovery stores failed consistency validation",
                        )
                    )
                    self._record(now, "BLOCKED")
                    return ProtectiveCycle(
                        now,
                        "BLOCKED",
                        "recovery consistency gate failed: " + "; ".join(consistency.issues),
                        None,
                    )
            marks = list(self.mark_provider())
            report = self.monitor.check(marks, checked_at=now)
            if not report.complete:
                self._record(now, "DEGRADED")
                return ProtectiveCycle(
                    now,
                    "DEGRADED",
                    "one or more open positions lack fresh marks",
                    report,
                )
            return ProtectiveCycle(now, "OK", "protective cycle completed", report)
        except Exception as exc:
            self.breaker.observe(
                FeedHealth(
                    feed_name="protective-service",
                    status=FeedStatus.DOWN,
                    last_message_at=None,
                    last_sequence=None,
                    checked_at=now,
                    reason=f"protective service failure: {type(exc).__name__}",
                )
            )
            try:
                self._record(now, "ERROR")
            # recording must not mask the ERROR cycle
            except Exception:  # nosec B110
                pass
            return ProtectiveCycle(now, "ERROR", f"{type(exc).__name__}: {exc}", None)

    def run_forever(
        self,
        *,
        stop_event: Event,
        wait: Callable[[float], bool] = lambda seconds: Event().wait(seconds),
        on_cycle: Callable[[ProtectiveCycle], None] = lambda cycle: None,
    ) -> None:
        """Supervisor controls shutdown; this method never starts on import."""
        while not stop_event.is_set():
            cycle = self.run_cycle()
            on_cycle(cycle)
            if stop_event.is_set():
                break
            wait(self.interval.total_seconds())
