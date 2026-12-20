import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.broker_event_processor import (
    BrokerEventProcessingError,
    SQLiteBrokerEventProcessor,
)
from akhand_arth.broker_order_lifecycle import (
    BrokerOrderEvent,
    NormalizedOrder,
    OrderStatus,
)
from akhand_arth.broker_order_store import SQLiteBrokerOrderStore



NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

def setup_processor(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "broker.sqlite3")
    processor = SQLiteBrokerEventProcessor(store)
    processor.register_order(
        NormalizedOrder(
            client_order_id="client-atomic",
            idempotency_key="idem-atomic",
            instrument_id="NSE:TEST",
            side="buy",
            quantity=8,
        ),
        now=NOW,
    )
    return processor


def broker_event(status, seconds=1, **kwargs):
    return BrokerOrderEvent(
        client_order_id="client-atomic",
        status=status,
        occurred_at=NOW + timedelta(seconds=seconds),
        **kwargs,
    )


def test_event_and_order_state_commit_atomically_and_survive_restart(tmp_path):
    processor = setup_processor(tmp_path)
    result, updated = processor.apply_event(
        event_id="evt-ack",
        event=broker_event(OrderStatus.SUBMITTING),
        received_at=NOW + timedelta(seconds=1),
    )
    assert result.accepted
    assert updated.status is OrderStatus.SUBMITTING

    restarted = SQLiteBrokerEventProcessor(processor.store)
    result, updated = restarted.apply_event(
        event_id="evt-ack-2",
        event=broker_event(
            OrderStatus.ACKNOWLEDGED,
            seconds=2,
            broker_order_id="BRK-ATOMIC",
        ),
        received_at=NOW + timedelta(seconds=2),
    )
    assert result.accepted
    assert updated.broker_order_id == "BRK-ATOMIC"
    assert restarted.get_order("client-atomic").status is OrderStatus.ACKNOWLEDGED


def test_duplicate_event_is_idempotent_and_does_not_advance_state_twice(tmp_path):
    processor = setup_processor(tmp_path)
    event = broker_event(OrderStatus.SUBMITTING)
    first, _ = processor.apply_event(
        event_id="evt-dup", event=event, received_at=NOW + timedelta(seconds=1)
    )
    duplicate, current = processor.apply_event(
        event_id="evt-dup", event=event, received_at=NOW + timedelta(seconds=2)
    )
    assert first.accepted
    assert duplicate.duplicate
    assert current.status is OrderStatus.SUBMITTING


def test_invalid_event_does_not_enter_inbox_or_change_order_state(tmp_path):
    processor = setup_processor(tmp_path)
    with pytest.raises(BrokerEventProcessingError, match="invalid order transition"):
        processor.apply_event(
            event_id="evt-invalid",
            event=broker_event(OrderStatus.FILLED, cumulative_filled_quantity=8,
                               average_fill_price=100),
            received_at=NOW + timedelta(seconds=1),
        )
    assert processor.get_order("client-atomic").status is OrderStatus.CREATED
    with pytest.raises(BrokerEventProcessingError, match="invalid order transition"):
        processor.apply_event(
            event_id="evt-invalid",
            event=broker_event(OrderStatus.FILLED, cumulative_filled_quantity=8,
                               average_fill_price=100),
            received_at=NOW + timedelta(seconds=1),
        )


def test_event_id_reuse_with_different_payload_is_rejected(tmp_path):
    processor = setup_processor(tmp_path)
    first_event = broker_event(OrderStatus.SUBMITTING)
    processor.apply_event(
        event_id="evt-reuse", event=first_event, received_at=NOW + timedelta(seconds=1)
    )
    with pytest.raises(BrokerEventProcessingError, match="reused"):
        processor.apply_event(
            event_id="evt-reuse",
            event=broker_event(OrderStatus.SUBMITTING, seconds=2),
            received_at=NOW + timedelta(seconds=2),
        )


def test_event_for_unknown_order_is_rejected_without_inbox_insert(tmp_path):
    store = SQLiteBrokerOrderStore(tmp_path / "broker.sqlite3")
    processor = SQLiteBrokerEventProcessor(store)
    with pytest.raises(BrokerEventProcessingError, match="not registered"):
        processor.apply_event(
            event_id="evt-no-order",
            event=broker_event(OrderStatus.SUBMITTING),
            received_at=NOW + timedelta(seconds=1),
        )

def test_stream_event_atomically_advances_cursor_with_order_state(tmp_path):
    processor = setup_processor(tmp_path)
    processor.initialize_stream_cursor("orders", sequence=100, observed_at=NOW)
    result, updated = processor.apply_event(
        event_id="evt-stream-101",
        event=broker_event(OrderStatus.SUBMITTING),
        received_at=NOW + timedelta(seconds=1),
        stream_id="orders",
        sequence=101,
    )
    assert result.accepted
    assert updated.status is OrderStatus.SUBMITTING
    assert processor.get_stream_sequence("orders") == 101
    restarted = SQLiteBrokerEventProcessor(processor.store)
    assert restarted.get_stream_sequence("orders") == 101
    assert restarted.get_order("client-atomic").status is OrderStatus.SUBMITTING


def test_stream_gap_rejects_event_without_changing_inbox_state_or_cursor(tmp_path):
    processor = setup_processor(tmp_path)
    processor.initialize_stream_cursor("orders", sequence=100, observed_at=NOW)
    with pytest.raises(BrokerEventProcessingError, match="sequence gap"):
        processor.apply_event(
            event_id="evt-stream-gap",
            event=broker_event(OrderStatus.SUBMITTING),
            received_at=NOW + timedelta(seconds=1),
            stream_id="orders",
            sequence=103,
        )
    assert processor.get_stream_sequence("orders") == 100
    assert processor.get_order("client-atomic").status is OrderStatus.CREATED
    with sqlite3.connect(processor.store.database_path) as db:
        count = db.execute(
            "SELECT COUNT(*) FROM broker_order_inbox WHERE event_id='evt-stream-gap'"
        ).fetchone()[0]
    assert count == 0


def test_stream_invalid_transition_does_not_advance_cursor(tmp_path):
    processor = setup_processor(tmp_path)
    processor.initialize_stream_cursor("orders", sequence=5, observed_at=NOW)
    with pytest.raises(BrokerEventProcessingError, match="invalid order transition"):
        processor.apply_event(
            event_id="evt-stream-invalid",
            event=broker_event(
                OrderStatus.FILLED,
                cumulative_filled_quantity=8,
                average_fill_price=100,
            ),
            received_at=NOW + timedelta(seconds=1),
            stream_id="orders",
            sequence=6,
        )
    assert processor.get_stream_sequence("orders") == 5
    assert processor.get_order("client-atomic").status is OrderStatus.CREATED


def test_stream_duplicate_event_delivery_is_idempotent(tmp_path):
    processor = setup_processor(tmp_path)
    processor.initialize_stream_cursor("orders", sequence=10, observed_at=NOW)
    event = broker_event(OrderStatus.SUBMITTING)
    first, _ = processor.apply_event(
        event_id="evt-stream-11",
        event=event,
        received_at=NOW + timedelta(seconds=1),
        stream_id="orders",
        sequence=11,
    )
    duplicate, current = processor.apply_event(
        event_id="evt-stream-11",
        event=event,
        received_at=NOW + timedelta(seconds=2),
        stream_id="orders",
        sequence=11,
    )
    assert first.accepted
    assert duplicate.duplicate
    assert current.status is OrderStatus.SUBMITTING
    assert processor.get_stream_sequence("orders") == 11


def test_duplicate_event_id_with_different_stream_sequence_is_rejected(tmp_path):
    processor = setup_processor(tmp_path)
    processor.initialize_stream_cursor("orders", sequence=20, observed_at=NOW)
    event = broker_event(OrderStatus.SUBMITTING)
    processor.apply_event(
        event_id="evt-stream-binding",
        event=event,
        received_at=NOW + timedelta(seconds=1),
        stream_id="orders",
        sequence=21,
    )
    with pytest.raises(BrokerEventProcessingError, match="reused"):
        processor.apply_event(
            event_id="evt-stream-binding",
            event=event,
            received_at=NOW + timedelta(seconds=2),
            stream_id="orders",
            sequence=22,
        )
    assert processor.get_stream_sequence("orders") == 21
