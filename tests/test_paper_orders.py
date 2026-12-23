from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.paper_orders import (
    OrderLifecycleError,
    PaperOrderLifecycle,
    PaperOrderStatus,
    SQLitePaperOrderLedger,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_order(engine, **overrides):
    values = dict(
        proposal_id="proposal-001",
        instrument="NIFTY-FUT",
        side="buy",
        quantity=10,
        stop_price=99,
        target_price=105,
        at=NOW,
    )
    values.update(overrides)
    return engine.place(**values)


def test_place_creates_pending_order_and_audit_event():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    assert order.status is PaperOrderStatus.PENDING
    assert order.events[0].event_type == "placed"
    assert order.events[0].reason == "paper simulation only"


def test_partial_then_full_fill_updates_weighted_average_entry():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=4, price=100, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.PARTIALLY_FILLED
    engine.fill(order.order_id, quantity=6, price=102, at=NOW + timedelta(seconds=2))
    assert order.status is PaperOrderStatus.FILLED
    assert order.average_entry_price == pytest.approx(101.2)


def test_rejects_overfill_and_nonpositive_fill():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    with pytest.raises(OrderLifecycleError, match="exceeds"):
        engine.fill(order.order_id, quantity=11, price=100, at=NOW)
    with pytest.raises(OrderLifecycleError, match="positive"):
        engine.fill(order.order_id, quantity=1, price=0, at=NOW)


def test_cancel_pending_order_records_remaining_quantity():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.cancel(order.order_id, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.CANCELLED
    assert order.events[-1].quantity == 10


def test_cancel_partially_filled_order_preserves_filled_quantity():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=3, price=100, at=NOW)
    engine.cancel(order.order_id, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.CANCELLED
    assert order.filled_quantity == 3
    assert order.open_quantity == 3


def test_reject_pending_order_requires_reason():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    with pytest.raises(OrderLifecycleError, match="reason"):
        engine.reject(order.order_id, at=NOW, reason="")
    engine.reject(order.order_id, at=NOW, reason="risk veto")
    assert order.status is PaperOrderStatus.REJECTED


def test_long_stop_trigger_closes_open_quantity():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(order.order_id, price=98.5, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.STOPPED
    assert order.open_quantity == 0
    assert order.average_exit_price == 98.5
    assert order.events[-1].event_type == "stop_triggered"


def test_long_target_trigger_closes_open_quantity():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(order.order_id, price=106, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.TARGET_HIT
    assert order.open_quantity == 0


def test_short_stop_and_target_directions_are_reversed():
    engine = PaperOrderLifecycle()
    stop_order = make_order(
        engine, proposal_id="short-stop", side="sell", stop_price=101, target_price=95
    )
    engine.fill(stop_order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(stop_order.order_id, price=102, at=NOW + timedelta(seconds=1))
    assert stop_order.status is PaperOrderStatus.STOPPED
    target_order = make_order(
        engine, proposal_id="short-target", side="sell", stop_price=101, target_price=95
    )
    engine.fill(target_order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(target_order.order_id, price=94, at=NOW + timedelta(seconds=1))
    assert target_order.status is PaperOrderStatus.TARGET_HIT


def test_stop_takes_priority_if_stop_and_target_both_crossed_by_gap():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(order.order_id, price=98, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.STOPPED


def test_open_order_ignores_marks_and_closed_order_is_immutable():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.mark_price(order.order_id, price=98, at=NOW)
    assert order.status is PaperOrderStatus.PENDING
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    engine.mark_price(order.order_id, price=98, at=NOW)
    event_count = len(order.events)
    engine.mark_price(order.order_id, price=110, at=NOW + timedelta(seconds=1))
    assert len(order.events) == event_count


def test_invalid_timestamp_and_unknown_order_rejected():
    engine = PaperOrderLifecycle()
    with pytest.raises(OrderLifecycleError, match="timezone"):
        make_order(engine, at=datetime(2026, 12, 20, 12, 0))
    with pytest.raises(OrderLifecycleError, match="unknown"):
        engine.cancel("missing", at=NOW)


def test_invalid_side_stop_target_and_quantity_rejected():
    engine = PaperOrderLifecycle()
    with pytest.raises(OrderLifecycleError, match="side"):
        make_order(engine, side="hold")
    with pytest.raises(OrderLifecycleError, match="target"):
        make_order(engine, target_price=98)
    with pytest.raises(OrderLifecycleError, match="positive"):
        make_order(engine, quantity=0)


def test_durable_order_and_events_survive_restart(tmp_path):
    database = tmp_path / "orders.sqlite3"
    first = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    order = make_order(first)
    first.fill(order.order_id, quantity=4, price=100, at=NOW + timedelta(seconds=1))
    restarted = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    restored = restarted.orders[order.order_id]
    assert restored.status is PaperOrderStatus.PARTIALLY_FILLED
    assert restored.filled_quantity == 4
    assert [event.event_type for event in restored.events] == ["placed", "fill"]


def test_durable_stop_trigger_and_event_survive_restart(tmp_path):
    database = tmp_path / "orders.sqlite3"
    first = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    order = make_order(first)
    first.fill(order.order_id, quantity=10, price=100, at=NOW)
    first.mark_price(order.order_id, price=98, at=NOW + timedelta(seconds=1))
    restarted = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    restored = restarted.orders[order.order_id]
    assert restored.status is PaperOrderStatus.STOPPED
    assert restored.open_quantity == 0
    assert restored.events[-1].event_type == "stop_triggered"


def test_duplicate_proposal_is_rejected_after_restart(tmp_path):
    database = tmp_path / "orders.sqlite3"
    first = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    make_order(first)
    restarted = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    with pytest.raises(OrderLifecycleError, match="already been used"):
        make_order(restarted)


def test_memory_database_is_rejected_as_not_durable():
    with pytest.raises(OrderLifecycleError, match="file-backed"):
        SQLitePaperOrderLedger(":memory:")


def test_cancelled_partial_fill_remains_under_stop_target_monitoring():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    engine.fill(order.order_id, quantity=3, price=100, at=NOW)
    engine.cancel(order.order_id, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.CANCELLED
    assert engine.open_positions() == [order]
    engine.mark_price(order.order_id, price=98, at=NOW + timedelta(seconds=2))
    assert order.status is PaperOrderStatus.STOPPED
    assert order.open_quantity == 0


def test_fill_outside_protective_bracket_is_rejected_without_mutation():
    engine = PaperOrderLifecycle()
    order = make_order(engine)
    with pytest.raises(OrderLifecycleError, match="protective"):
        engine.fill(order.order_id, quantity=2, price=98, at=NOW)
    assert order.filled_quantity == 0
    assert order.status is PaperOrderStatus.PENDING


def test_open_positions_include_partial_filled_and_exclude_flat_orders():
    engine = PaperOrderLifecycle()
    partial = make_order(engine, proposal_id="partial")
    engine.fill(partial.order_id, quantity=2, price=100, at=NOW)
    make_order(engine, proposal_id="flat")
    assert engine.open_positions() == [partial]
    engine.mark_price(partial.order_id, price=98, at=NOW + timedelta(seconds=1))
    assert engine.open_positions() == []


def test_failed_durable_fill_rolls_back_database_and_memory(tmp_path):
    database = tmp_path / "atomic-orders.sqlite3"
    ledger = SQLitePaperOrderLedger(database)
    engine = PaperOrderLifecycle(ledger)
    order = make_order(engine)
    before_events = list(order.events)
    with ledger._connect() as connection:
        connection.execute("""
            CREATE TRIGGER fail_fill_event BEFORE INSERT ON paper_order_events
            WHEN json_extract(NEW.event_json, '$.event_type') = 'fill'
            BEGIN SELECT RAISE(ABORT, 'injected event write failure'); END
        """)
    with pytest.raises(OrderLifecycleError, match="duplicate proposal or event"):
        engine.fill(order.order_id, quantity=4, price=100, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.PENDING
    assert order.filled_quantity == 0
    assert order.average_entry_price is None
    assert order.events == before_events
    restored = PaperOrderLifecycle(SQLitePaperOrderLedger(database)).orders[order.order_id]
    assert restored.status is PaperOrderStatus.PENDING
    assert restored.filled_quantity == 0
    assert [event.event_type for event in restored.events] == ["placed"]


def test_failed_durable_stop_does_not_mutate_open_position(tmp_path):
    database = tmp_path / "atomic-stop.sqlite3"
    ledger = SQLitePaperOrderLedger(database)
    engine = PaperOrderLifecycle(ledger)
    order = make_order(engine)
    engine.fill(order.order_id, quantity=10, price=100, at=NOW)
    before_events = list(order.events)
    with ledger._connect() as connection:
        connection.execute("""
            CREATE TRIGGER fail_stop_event BEFORE INSERT ON paper_order_events
            WHEN json_extract(NEW.event_json, '$.event_type') = 'stop_triggered'
            BEGIN SELECT RAISE(ABORT, 'injected stop write failure'); END
        """)
    with pytest.raises(OrderLifecycleError):
        engine.mark_price(order.order_id, price=98, at=NOW + timedelta(seconds=1))
    assert order.status is PaperOrderStatus.FILLED
    assert order.exited_quantity == 0
    assert order.open_quantity == 10
    assert order.events == before_events
    restored = PaperOrderLifecycle(SQLitePaperOrderLedger(database)).orders[order.order_id]
    assert restored.status is PaperOrderStatus.FILLED
    assert restored.open_quantity == 10


def test_stale_second_engine_cannot_overwrite_newer_order_version(tmp_path):
    database = tmp_path / "versioned-orders.sqlite3"
    first = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    order = make_order(first)
    second = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    stale_order = second.orders[order.order_id]
    assert order.version == 1
    assert stale_order.version == 1

    first.fill(order.order_id, quantity=2, price=100, at=NOW + timedelta(seconds=1))
    assert order.version == 2
    with pytest.raises(OrderLifecycleError, match="stale order version"):
        second.fill(stale_order.order_id, quantity=3, price=101, at=NOW + timedelta(seconds=2))

    assert stale_order.filled_quantity == 0
    assert stale_order.version == 1
    restored = PaperOrderLifecycle(SQLitePaperOrderLedger(database)).orders[order.order_id]
    assert restored.filled_quantity == 2
    assert restored.version == 2
    assert [event.event_type for event in restored.events] == ["placed", "fill"]


def test_durable_order_version_increments_once_per_committed_transition(tmp_path):
    database = tmp_path / "version-increments.sqlite3"
    engine = PaperOrderLifecycle(SQLitePaperOrderLedger(database))
    order = make_order(engine)
    assert order.version == 1
    engine.fill(order.order_id, quantity=4, price=100, at=NOW + timedelta(seconds=1))
    assert order.version == 2
    engine.cancel(order.order_id, at=NOW + timedelta(seconds=2))
    assert order.version == 3
    restored = PaperOrderLifecycle(SQLitePaperOrderLedger(database)).orders[order.order_id]
    assert restored.version == 3
