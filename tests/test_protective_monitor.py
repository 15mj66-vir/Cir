from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.paper_orders import PaperOrderLifecycle, PaperOrderStatus
from akhand_arth.protective_monitor import (
    PaperProtectiveMonitor,
    ProtectiveMark,
    ProtectiveMonitorError,
    SQLiteProtectiveAudit,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def open_order(engine, proposal_id="p-1"):
    order = engine.place(
        proposal_id=proposal_id,
        instrument="NIFTY-FUT",
        side="buy",
        quantity=10,
        stop_price=99,
        target_price=105,
        at=NOW,
    )
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    return order


def mark(order, price=100, observed=NOW, received=NOW):
    return ProtectiveMark(order.order_id, price, observed, received, "test-feed")


def test_fresh_mark_monitors_and_simulates_stop_exit(tmp_path):
    engine = PaperOrderLifecycle()
    order = open_order(engine)
    audit = SQLiteProtectiveAudit(tmp_path / "protective.sqlite3")
    monitor = PaperProtectiveMonitor(lifecycle=engine, audit=audit)
    report = monitor.check([mark(order, price=98)], checked_at=NOW + timedelta(seconds=1))
    assert report.complete
    assert order.status is PaperOrderStatus.STOPPED
    assert report.actions[0].action == "SIMULATED_EXIT"
    assert audit.list_events()[0]["action"] == "SIMULATED_EXIT"


def test_missing_or_stale_mark_alerts_without_fabricating_exit(tmp_path):
    engine = PaperOrderLifecycle()
    order = open_order(engine)
    monitor = PaperProtectiveMonitor(
        lifecycle=engine,
        audit=SQLiteProtectiveAudit(tmp_path / "audit.sqlite3"),
    )
    missing = monitor.check([], checked_at=NOW + timedelta(seconds=1))
    assert not missing.complete
    assert missing.missing_order_ids == (order.order_id,)
    assert order.open_quantity == 10
    stale = monitor.check(
        [
            mark(
                order,
                price=98,
                observed=NOW - timedelta(seconds=10),
                received=NOW - timedelta(seconds=10),
            )
        ],
        checked_at=NOW,
    )
    assert stale.stale_order_ids == (order.order_id,)
    assert order.open_quantity == 10


def test_invalid_duplicate_unknown_or_future_marks_rejected(tmp_path):
    engine = PaperOrderLifecycle()
    order = open_order(engine)
    other = open_order(engine, "p-2")
    monitor = PaperProtectiveMonitor(
        lifecycle=engine,
        audit=SQLiteProtectiveAudit(tmp_path / "audit.sqlite3"),
    )
    with pytest.raises(ProtectiveMonitorError, match="duplicate"):
        monitor.check([mark(order), mark(order)], checked_at=NOW)
    with pytest.raises(ProtectiveMonitorError, match="non-open"):
        monitor.check(
            [
                mark(
                    PaperOrderLifecycle().place(
                        proposal_id="x",
                        instrument="X",
                        side="buy",
                        quantity=1,
                        stop_price=9,
                        target_price=11,
                        at=NOW,
                    )
                )
            ],
            checked_at=NOW,
        )
    with pytest.raises(ProtectiveMonitorError, match="future-dated"):
        monitor.check(
            [mark(order, observed=NOW + timedelta(seconds=1), received=NOW + timedelta(seconds=1))],
            checked_at=NOW,
        )
    assert other.open_quantity == 10


def test_bad_price_is_rejected_and_position_stays_open(tmp_path):
    engine = PaperOrderLifecycle()
    order = open_order(engine)
    monitor = PaperProtectiveMonitor(
        lifecycle=engine,
        audit=SQLiteProtectiveAudit(tmp_path / "audit.sqlite3"),
    )
    with pytest.raises(ProtectiveMonitorError, match="positive and finite"):
        monitor.check([mark(order, price=float("nan"))], checked_at=NOW)
    assert order.open_quantity == 10


def test_replaying_same_protective_cycle_does_not_duplicate_audit(tmp_path):
    engine = PaperOrderLifecycle()
    order = open_order(engine)
    audit = SQLiteProtectiveAudit(tmp_path / "idempotent-audit.sqlite3")
    monitor = PaperProtectiveMonitor(lifecycle=engine, audit=audit)
    checked_at = NOW + timedelta(seconds=1)
    fresh_mark = mark(order, price=100, observed=NOW, received=NOW)
    first = monitor.check([fresh_mark], checked_at=checked_at)
    second = monitor.check([fresh_mark], checked_at=checked_at)
    assert first.actions[0].event_id
    assert second.actions[0].event_id == first.actions[0].event_id
    events = audit.list_events()
    assert len(events) == 1
    assert events[0]["idempotency_key"] == first.actions[0].event_id
