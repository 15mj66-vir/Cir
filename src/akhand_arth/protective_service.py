"""Supervised periodic runner for paper protective monitoring; no broker actions."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from threading import Event
from typing import Callable, Iterable

from akhand_arth.feed_health import FeedHealth, FeedStatus
from akhand_arth.market_data_circuit_breaker import MarketDataCircuitBreaker
from akhand_arth.protective_monitor import (
    PaperProtectiveMonitor, ProtectiveMark, ProtectiveMonitorReport,
)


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
    """Runs one bounded cycle at a time; missing/unhealthy feed never triggers an exit."""

    def __init__(
        self, *, monitor: PaperProtectiveMonitor,
        breaker: MarketDataCircuitBreaker,
        mark_provider: Callable[[], Iterable[ProtectiveMark]],
        health_provider: Callable[[], FeedHealth],
        clock: Callable[[], datetime],
        interval: timedelta = timedelta(seconds=1),
        max_health_age: timedelta = timedelta(seconds=2),
    ):
        if interval.total_seconds() <= 0 or max_health_age.total_seconds() <= 0:
            raise ProtectiveServiceError("interval and max_health_age must be positive")
        self.monitor = monitor
        self.breaker = breaker
        self.mark_provider = mark_provider
        self.health_provider = health_provider
        self.clock = clock
        self.interval = interval
        self.max_health_age = max_health_age

    def run_cycle(self) -> ProtectiveCycle:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ProtectiveServiceError("service clock must return timezone-aware datetime")
        try:
            health = self.health_provider()
            self.breaker.observe(health)
            if health.status is not FeedStatus.HEALTHY:
                return ProtectiveCycle(now, "BLOCKED", "market feed is not HEALTHY", None)
            age = now - health.checked_at
            if age < timedelta(0) or age > self.max_health_age:
                self.breaker.observe(FeedHealth(
                    feed_name=health.feed_name, status=FeedStatus.DOWN,
                    last_message_at=health.last_message_at,
                    last_sequence=health.last_sequence, checked_at=now,
                    reason="feed health evidence is stale or future-dated",
                ))
                return ProtectiveCycle(now, "BLOCKED", "feed health evidence is stale or future-dated", None)
            marks = list(self.mark_provider())
            report = self.monitor.check(marks, checked_at=now)
            if not report.complete:
                return ProtectiveCycle(now, "DEGRADED", "one or more open positions lack fresh marks", report)
            return ProtectiveCycle(now, "OK", "protective cycle completed", report)
        except Exception as exc:
            self.breaker.observe(FeedHealth(
                feed_name="protective-service", status=FeedStatus.DOWN,
                last_message_at=None, last_sequence=None, checked_at=now,
                reason=f"protective service failure: {type(exc).__name__}",
            ))
            return ProtectiveCycle(now, "ERROR", f"{type(exc).__name__}: {exc}", None)

    def run_forever(
        self, *, stop_event: Event,
        wait: Callable[[float], bool] = lambda seconds: Event().wait(seconds),
        on_cycle: Callable[[ProtectiveCycle], None] = lambda cycle: None,
    ) -> None:
        """Supervised loop; stop_event is externally controlled by the service manager."""
        while not stop_event.is_set():
            cycle = self.run_cycle()
            on_cycle(cycle)
            if stop_event.is_set():
                break
            wait(self.interval.total_seconds())
