from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.broker_order_lifecycle import (
    BrokerOrderError,
    BrokerOrderEvent,
    NormalizedOrder,
    OrderStatus,
    apply_broker_order_event,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

def order():
    return NormalizedOrder(
        client_order_id="client-001",
        idempotency_key="idem-001",
        instrument_id="NSE:NIFTY26DEC25000CE",
        side="buy",
        quantity=10,
    )


def event(status, **kwargs):
    return BrokerOrderEvent(
        client_order_id="client-001",
        status=status,
        occurred_at=NOW + timedelta(seconds=kwargs.pop("seconds", 1)),
        **kwargs,
    )


def test_order_lifecycle_tracks_ack_partial_and_final_fill():
    current = apply_broker_order_event(
        order(),
        event(OrderStatus.SUBMITTING, seconds=1),
    )
    current = apply_broker_order_event(
        current,
        event(OrderStatus.ACKNOWLEDGED, broker_order_id="BRK-123", seconds=2),
    )
    current = apply_broker_order_event(
        current,
        event(
            OrderStatus.PARTIALLY_FILLED,
            broker_order_id="BRK-123",
            cumulative_filled_quantity=4,
            average_fill_price=101.25,
            seconds=3,
        ),
    )
    current = apply_broker_order_event(
        current,
        event(
            OrderStatus.FILLED,
            broker_order_id="BRK-123",
            cumulative_filled_quantity=10,
            average_fill_price=101.50,
            seconds=4,
        ),
    )
    assert current.status is OrderStatus.FILLED
    assert current.cumulative_filled_quantity == 10
    assert current.average_fill_price == 101.50


def test_cancel_pending_is_not_treated_as_cancelled_until_confirmation():
    current = apply_broker_order_event(order(), event(OrderStatus.SUBMITTING))
    current = apply_broker_order_event(
        current, event(OrderStatus.ACKNOWLEDGED, broker_order_id="BRK-9", seconds=2)
    )
    current = apply_broker_order_event(
        current, event(OrderStatus.CANCEL_PENDING, broker_order_id="BRK-9", seconds=3)
    )
    assert current.status is OrderStatus.CANCEL_PENDING
    current = apply_broker_order_event(
        current, event(OrderStatus.CANCELLED, broker_order_id="BRK-9", seconds=4)
    )
    assert current.status is OrderStatus.CANCELLED


def test_rejects_stale_event_and_fill_regression():
    current = apply_broker_order_event(order(), event(OrderStatus.SUBMITTING))
    current = apply_broker_order_event(
        current, event(OrderStatus.ACKNOWLEDGED, broker_order_id="BRK-1", seconds=2)
    )
    current = apply_broker_order_event(
        current,
        event(
            OrderStatus.PARTIALLY_FILLED,
            cumulative_filled_quantity=5,
            average_fill_price=100,
            seconds=3,
        ),
    )
    with pytest.raises(BrokerOrderError, match="stale"):
        apply_broker_order_event(
            current,
            event(
                OrderStatus.PARTIALLY_FILLED,
                cumulative_filled_quantity=6,
                average_fill_price=100,
                seconds=2,
            ),
        )
    with pytest.raises(BrokerOrderError, match="regressed"):
        apply_broker_order_event(
            current,
            event(
                OrderStatus.PARTIALLY_FILLED,
                cumulative_filled_quantity=3,
                average_fill_price=100,
                seconds=4,
            ),
        )


@pytest.mark.parametrize(
    ("status", "filled", "expected"),
    [
        (OrderStatus.FILLED, 9, "full cumulative quantity"),
        (OrderStatus.PARTIALLY_FILLED, 0, "partial cumulative quantity"),
        (OrderStatus.PARTIALLY_FILLED, 10, "partial cumulative quantity"),
        (OrderStatus.ACKNOWLEDGED, 1, "cannot add fills"),
    ],
)
def test_rejects_inconsistent_broker_fill_quantities(status, filled, expected):
    current = apply_broker_order_event(order(), event(OrderStatus.SUBMITTING))
    if status is not OrderStatus.ACKNOWLEDGED:  # fills are only legal after the broker's ack
        current = apply_broker_order_event(
            current, event(OrderStatus.ACKNOWLEDGED, broker_order_id="BRK-1")
        )
    with pytest.raises(BrokerOrderError, match=expected):
        apply_broker_order_event(
            current,
            event(
                status,
                cumulative_filled_quantity=filled,
                average_fill_price=100,
                seconds=2,
            ),
        )


def test_terminal_order_rejects_late_broker_event():
    current = apply_broker_order_event(order(), event(OrderStatus.SUBMITTING))
    current = apply_broker_order_event(
        current, event(OrderStatus.REJECTED, reject_reason="risk check", seconds=2)
    )
    with pytest.raises(BrokerOrderError, match="terminal"):
        apply_broker_order_event(
            current,
            event(OrderStatus.ACKNOWLEDGED, broker_order_id="BRK-1", seconds=3),
        )
