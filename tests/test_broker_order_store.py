from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.broker_order_lifecycle import NormalizedOrder
from akhand_arth.broker_order_store import OrderTransportStoreError, SQLiteBrokerOrderStore

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def make_order(client_id="client-1", idempotency="idem-1"):
    return NormalizedOrder(
        client_order_id=client_id,
        idempotency_key=idempotency,
        instrument_id="NSE:TEST",
        side="buy",
        quantity=5,
    )


def test_outbox_enqueue_claim_and_submit_are_durable(tmp_path):
    path = tmp_path / "orders.sqlite3"
    store = SQLiteBrokerOrderStore(path)
    record = store.enqueue(make_order(), now=NOW)
    assert record.state == "pending"
    claimed = store.claim("client-1", now=NOW + timedelta(seconds=1))
    assert claimed.state == "claimed"
    assert claimed.attempt_count == 1

    restarted = SQLiteBrokerOrderStore(path)
    with pytest.raises(OrderTransportStoreError, match="already claimed"):
        restarted.claim("client-1", now=NOW + timedelta(seconds=2))
    submitted = restarted.mark_submitted(
        "client-1", broker_order_id="BRK-001", now=NOW + timedelta(seconds=3)
    )
    assert submitted.state == "submitted"


def test_duplicate_order_identity_or_idempotency_is_rejected(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "orders.sqlite3")
    store.enqueue(make_order(), now=NOW)
    with pytest.raises(OrderTransportStoreError, match="already exists"):
        store.enqueue(make_order(client_id="client-2"), now=NOW)
    with pytest.raises(OrderTransportStoreError, match="already exists"):
        store.enqueue(make_order(client_id="client-3"), now=NOW)


def test_ambiguous_submit_is_marked_unknown_and_never_auto_requeued(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "orders.sqlite3")
    store.enqueue(make_order(), now=NOW)
    store.claim("client-1", now=NOW + timedelta(seconds=1))
    unknown = store.mark_unknown(
        "client-1",
        reason="network timeout after request write",
        now=NOW + timedelta(seconds=2),
    )
    assert unknown.state == "unknown"
    with pytest.raises(OrderTransportStoreError, match="already claimed"):
        store.claim("client-1", now=NOW + timedelta(seconds=3))


def test_inbox_deduplicates_identical_events_and_rejects_event_id_reuse(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "orders.sqlite3")
    first = store.receive_event(
        event_id="evt-1",
        client_order_id="client-1",
        payload={"status": "acknowledged", "broker_order_id": "BRK-1"},
        received_at=NOW,
    )
    duplicate = store.receive_event(
        event_id="evt-1",
        client_order_id="client-1",
        payload={"status": "acknowledged", "broker_order_id": "BRK-1"},
        received_at=NOW + timedelta(seconds=1),
    )
    assert first.accepted and not first.duplicate
    assert not duplicate.accepted and duplicate.duplicate
    with pytest.raises(OrderTransportStoreError, match="reused"):
        store.receive_event(
            event_id="evt-1",
            client_order_id="client-1",
            payload={"status": "filled"},
            received_at=NOW,
        )


def test_outbox_requires_timezone_aware_timestamps(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "orders.sqlite3")
    with pytest.raises(OrderTransportStoreError, match="timezone-aware"):
        store.enqueue(make_order(), now=datetime(2026, 12, 20, 12, 0))
