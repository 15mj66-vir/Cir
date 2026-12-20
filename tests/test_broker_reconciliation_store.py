from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.broker_reconciliation import (
    BrokerOrderEvent,
    BrokerOrderRecord,
)
from akhand_arth.broker_reconciliation import (
    ReconciledOrderStatus as Status,
)
from akhand_arth.broker_reconciliation_store import SqliteBrokerReconciliationStore


def test_broker_reconciliation_is_durable_and_event_idempotent(tmp_path):
    path = tmp_path / "broker-reconciliation.db"
    store = SqliteBrokerReconciliationStore(path)
    record = BrokerOrderRecord(client_order_id="client-1", requested_units=100)
    store.register(record)
    event = BrokerOrderEvent(
        event_id="broker-event-1",
        broker_order_id="broker-1",
        status=Status.PARTIALLY_FILLED,
        cumulative_filled_units=40,
        average_fill_price=100,
        event_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    result = store.apply("client-1", event)
    assert result.accepted and result.record.cumulative_filled_units == 40
    duplicate = store.apply("client-1", event)
    assert duplicate.accepted and duplicate.duplicate
    store.close()

    reopened = SqliteBrokerReconciliationStore(path)
    saved = reopened.get("client-1")
    assert saved is not None
    assert saved.status is Status.PARTIALLY_FILLED
    assert saved.cumulative_filled_units == 40
    assert reopened.apply("client-1", event).duplicate
    reopened.close()


def test_unknown_order_is_not_registered_or_assumed_safe(tmp_path):
    store = SqliteBrokerReconciliationStore(tmp_path / "broker.db")
    event = BrokerOrderEvent(
        event_id="e1",
        broker_order_id="b1",
        status=Status.ACKNOWLEDGED,
        cumulative_filled_units=0,
        average_fill_price=0,
        event_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    try:
        store.apply("missing", event)
    except KeyError as exc:
        assert "not registered" in str(exc)
    else:
        raise AssertionError("unregistered order must be rejected")
    store.close()


def test_competing_events_do_not_overwrite_newer_cumulative_fill(tmp_path):
    store = SqliteBrokerReconciliationStore(tmp_path / "broker.db")
    store.register(BrokerOrderRecord(client_order_id="client-1", requested_units=100))
    base = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    events = [
        BrokerOrderEvent(
            event_id=f"event-{units}",
            broker_order_id="broker-1",
            status=Status.PARTIALLY_FILLED,
            cumulative_filled_units=units,
            average_fill_price=100,
            event_at=base + timedelta(seconds=units),
        )
        for units in (20, 60)
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda item: store.apply("client-1", item), events))
    saved = store.get("client-1")
    assert saved is not None
    assert saved.cumulative_filled_units in (20, 60)
    assert all(result.accepted or result.requires_kill_switch for result in results)
    store.close()


def test_event_id_cannot_be_reused_for_another_order(tmp_path):
    store = SqliteBrokerReconciliationStore(tmp_path / "broker.db")
    store.register(BrokerOrderRecord(client_order_id="client-A", requested_units=100))
    store.register(BrokerOrderRecord(client_order_id="client-B", requested_units=100))
    event = BrokerOrderEvent(
        event_id="globally-unique-event",
        broker_order_id="broker-A",
        status=Status.ACKNOWLEDGED,
        cumulative_filled_units=0,
        average_fill_price=0,
        event_at=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    assert store.apply("client-A", event).accepted
    with pytest.raises(ValueError, match="reused for a different client order"):
        store.apply("client-B", event)
    assert store.get("client-B").status is Status.SUBMIT_PENDING
    store.close()
