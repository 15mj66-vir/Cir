from datetime import UTC, datetime, timedelta
from threading import Event

from akhand_arth.feed_health import assess_feed_health
from akhand_arth.market_data_circuit_breaker import BreakerState, MarketDataCircuitBreaker
from akhand_arth.paper_orders import PaperOrderLifecycle
from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint
from akhand_arth.protective_monitor import (
    PaperProtectiveMonitor,
    ProtectiveMark,
    SQLiteProtectiveAudit,
)
from akhand_arth.protective_service import PaperProtectiveService

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def healthy():
    return assess_feed_health(
        feed_name="nse",
        last_message_at=NOW,
        last_sequence=10,
        checked_at=NOW,
    )


def build_service(tmp_path, *, health_provider=None, marks=None, clock=lambda: NOW):
    lifecycle = PaperOrderLifecycle()
    order = lifecycle.place(
        proposal_id="p",
        instrument="NIFTY-FUT",
        side="buy",
        quantity=2,
        stop_price=99,
        target_price=105,
        at=NOW,
    )
    lifecycle.fill(order.order_id, quantity=2, price=100, at=NOW)
    monitor = PaperProtectiveMonitor(
        lifecycle=lifecycle,
        audit=SQLiteProtectiveAudit(tmp_path / "protective.sqlite3"),
    )
    breaker = MarketDataCircuitBreaker(started_at=NOW)
    service = PaperProtectiveService(
        monitor=monitor,
        breaker=breaker,
        mark_provider=lambda: (
            marks
            if marks is not None
            else [ProtectiveMark(order.order_id, 100, NOW, NOW, "test-feed")]
        ),
        health_provider=health_provider or healthy,
        clock=clock,
    )
    return service, breaker, order


def test_run_cycle_checks_positions_and_reports_ok(tmp_path):
    service, breaker, order = build_service(tmp_path)
    result = service.run_cycle()
    assert result.outcome == "OK"
    assert result.report.complete
    assert order.open_quantity == 2
    assert breaker.snapshot.state is BreakerState.CLOSED


def test_unhealthy_or_stale_feed_blocks_mark_processing(tmp_path):
    def degraded():
        return assess_feed_health(
            feed_name="nse",
            last_message_at=NOW - timedelta(seconds=3),
            last_sequence=9,
            checked_at=NOW,
        )

    service, breaker, order = build_service(tmp_path, health_provider=degraded)
    result = service.run_cycle()
    assert result.outcome == "BLOCKED"
    assert order.open_quantity == 2
    assert breaker.snapshot.state is BreakerState.OPEN

    def old_health():
        return assess_feed_health(
            feed_name="nse",
            last_message_at=NOW - timedelta(seconds=1),
            last_sequence=10,
            checked_at=NOW - timedelta(seconds=5),
        )

    service2, breaker2, _ = build_service(
        tmp_path,
        health_provider=old_health,
    )
    assert service2.run_cycle().outcome == "BLOCKED"
    assert breaker2.snapshot.state is BreakerState.OPEN


def test_missing_mark_degrades_cycle_and_does_not_fake_exit(tmp_path):
    service, _, order = build_service(tmp_path, marks=[])
    result = service.run_cycle()
    assert result.outcome == "DEGRADED"
    assert order.open_quantity == 2


def test_run_forever_stops_on_external_event(tmp_path):
    service, _, _ = build_service(tmp_path)
    stop = Event()
    cycles = []

    def wait(_seconds):
        stop.set()
        return True

    service.run_forever(stop_event=stop, wait=wait, on_cycle=cycles.append)
    assert len(cycles) == 1
    assert cycles[0].outcome == "OK"


def test_bad_clock_is_rejected(tmp_path):
    service, _, _ = build_service(
        tmp_path,
        clock=lambda: datetime(2026, 12, 20, 12, 0),
    )
    try:
        service.run_cycle()
    except Exception as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("naive clock must be rejected")


def test_provider_exception_trips_breaker_and_reports_error(tmp_path):
    def broken_provider():
        raise RuntimeError("feed adapter unavailable")

    service, breaker, order = build_service(tmp_path)
    service.mark_provider = broken_provider
    result = service.run_cycle()
    assert result.outcome == "ERROR"
    assert "feed adapter unavailable" in result.reason
    assert breaker.snapshot.state is BreakerState.OPEN
    assert order.open_quantity == 2


def test_restart_recovery_validates_feed_before_processing_positions(tmp_path):
    lifecycle = PaperOrderLifecycle()
    order = lifecycle.place(
        proposal_id="recovery",
        instrument="NIFTY-FUT",
        side="buy",
        quantity=2,
        stop_price=99,
        target_price=105,
        at=NOW,
    )
    lifecycle.fill(order.order_id, quantity=2, price=100, at=NOW)
    monitor = PaperProtectiveMonitor(
        lifecycle=lifecycle, audit=SQLiteProtectiveAudit(tmp_path / "audit.sqlite3")
    )
    checkpoint_path = tmp_path / "checkpoint.sqlite3"
    checkpoint = SQLiteProtectiveCheckpoint(checkpoint_path)
    breaker = MarketDataCircuitBreaker(started_at=NOW)
    marks_called = []
    service = PaperProtectiveService(
        monitor=monitor,
        breaker=breaker,
        mark_provider=lambda: (
            marks_called.append(True) or [ProtectiveMark(order.order_id, 100, NOW, NOW, "feed")]
        ),
        health_provider=healthy,
        clock=lambda: NOW,
        checkpoint=checkpoint,
    )
    first = service.run_cycle()
    assert first.outcome == "RECOVERING"
    assert marks_called == []
    assert order.open_quantity == 2
    second_service = PaperProtectiveService(
        monitor=monitor,
        breaker=breaker,
        mark_provider=lambda: (
            marks_called.append(True) or [ProtectiveMark(order.order_id, 100, NOW, NOW, "feed")]
        ),
        health_provider=healthy,
        clock=lambda: NOW + timedelta(seconds=1),
        checkpoint=SQLiteProtectiveCheckpoint(checkpoint_path),
    )
    second = second_service.run_cycle()
    assert second.outcome == "OK"
    assert marks_called == [True]
    assert order.open_quantity == 2


def test_failed_recovery_consistency_gate_blocks_mark_provider(tmp_path):
    from akhand_arth.recovery_consistency import RecoveryConsistencyReport

    service, breaker, order = build_service(tmp_path)
    checkpoint = SQLiteProtectiveCheckpoint(tmp_path / "checkpoint.sqlite3")
    checkpoint.record(checked_at=NOW, outcome="OK")
    checkpoint.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    service.clock = lambda: NOW + timedelta(seconds=1)
    service.checkpoint = checkpoint
    service.recovery_check = lambda: RecoveryConsistencyReport(
        ready=False,
        order_count=1,
        open_position_count=1,
        audit_event_count=0,
        issues=("snapshot/event mismatch",),
    )
    called = []
    service.mark_provider = lambda: called.append(True) or []
    result = service.run_cycle()
    assert result.outcome == "BLOCKED"
    assert "snapshot/event mismatch" in result.reason
    assert called == []
    assert breaker.snapshot.state is BreakerState.OPEN
    assert order.open_quantity == 2
