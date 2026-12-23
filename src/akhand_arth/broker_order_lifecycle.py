"""Broker-grade normalized order lifecycle contracts and fail-closed reducer.

This module models exchange/broker acknowledgements and partial fills. It does
not connect to a broker or submit live orders.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Protocol


class BrokerOrderError(RuntimeError):
    """Raised when a broker lifecycle event is invalid or out of order."""


class OrderStatus(StrEnum):
    CREATED = "created"
    SUBMITTING = "submitting"
    ACKNOWLEDGED = "acknowledged"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCEL_PENDING = "cancel_pending"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    EXPIRED = "expired"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class NormalizedOrder:
    client_order_id: str
    idempotency_key: str
    instrument_id: str
    side: str
    quantity: int
    status: OrderStatus = OrderStatus.CREATED
    broker_order_id: str | None = None
    cumulative_filled_quantity: int = 0
    average_fill_price: float | None = None
    last_event_at: datetime | None = None
    reject_reason: str | None = None

    def __post_init__(self) -> None:
        if any(
            not value.strip()
            for value in (self.client_order_id, self.idempotency_key, self.instrument_id)
        ):
            raise ValueError("order identifiers are required")
        if self.side not in {"buy", "sell"} or self.quantity <= 0:
            raise ValueError("valid side and positive quantity are required")
        if not 0 <= self.cumulative_filled_quantity <= self.quantity:
            raise ValueError("cumulative fill quantity is outside order quantity")
        if self.average_fill_price is not None and (
            not math.isfinite(self.average_fill_price) or self.average_fill_price <= 0
        ):
            raise ValueError("average fill price must be positive and finite")
        if self.last_event_at is not None and (
            self.last_event_at.tzinfo is None or self.last_event_at.utcoffset() is None
        ):
            raise ValueError("broker event timestamp must be timezone-aware")


@dataclass(frozen=True)
class BrokerOrderEvent:
    client_order_id: str
    status: OrderStatus
    occurred_at: datetime
    broker_order_id: str | None = None
    cumulative_filled_quantity: int | None = None
    average_fill_price: float | None = None
    reject_reason: str | None = None

    def __post_init__(self) -> None:
        if not self.client_order_id.strip():
            raise ValueError("client_order_id is required")
        if self.occurred_at.tzinfo is None or self.occurred_at.utcoffset() is None:
            raise ValueError("broker event timestamp must be timezone-aware")


_TERMINAL = {OrderStatus.FILLED, OrderStatus.CANCELLED, OrderStatus.REJECTED, OrderStatus.EXPIRED}
_ALLOWED = {
    OrderStatus.CREATED: {OrderStatus.SUBMITTING, OrderStatus.REJECTED},
    OrderStatus.SUBMITTING: {OrderStatus.ACKNOWLEDGED, OrderStatus.REJECTED, OrderStatus.UNKNOWN},
    OrderStatus.ACKNOWLEDGED: {
        OrderStatus.PARTIALLY_FILLED,
        OrderStatus.FILLED,
        OrderStatus.CANCEL_PENDING,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
        OrderStatus.UNKNOWN,
    },
    OrderStatus.PARTIALLY_FILLED: {
        OrderStatus.PARTIALLY_FILLED,
        OrderStatus.FILLED,
        OrderStatus.CANCEL_PENDING,
        OrderStatus.CANCELLED,
        OrderStatus.EXPIRED,
        OrderStatus.UNKNOWN,
    },
    OrderStatus.CANCEL_PENDING: {
        OrderStatus.PARTIALLY_FILLED,
        OrderStatus.FILLED,
        OrderStatus.CANCELLED,
        OrderStatus.UNKNOWN,
    },
    OrderStatus.UNKNOWN: {
        OrderStatus.ACKNOWLEDGED,
        OrderStatus.PARTIALLY_FILLED,
        OrderStatus.FILLED,
        OrderStatus.CANCEL_PENDING,
        OrderStatus.CANCELLED,
        OrderStatus.REJECTED,
        OrderStatus.EXPIRED,
    },
}


def apply_broker_order_event(order: NormalizedOrder, event: BrokerOrderEvent) -> NormalizedOrder:
    """Apply one monotonic broker event; duplicate/stale/contradictory events fail closed."""
    if event.client_order_id != order.client_order_id:
        raise BrokerOrderError("broker event client_order_id mismatch")
    if order.last_event_at is not None and event.occurred_at < order.last_event_at:
        raise BrokerOrderError("stale broker event timestamp")
    if order.status in _TERMINAL:
        raise BrokerOrderError("terminal order cannot accept further broker events")
    if event.status not in _ALLOWED.get(order.status, set()):
        raise BrokerOrderError(
            f"invalid order transition: {order.status.value} -> {event.status.value}"
        )
    filled = (
        order.cumulative_filled_quantity
        if event.cumulative_filled_quantity is None
        else event.cumulative_filled_quantity
    )
    if filled < order.cumulative_filled_quantity or filled > order.quantity:
        raise BrokerOrderError("broker cumulative fill quantity regressed or exceeded order")
    if event.status is OrderStatus.FILLED and filled != order.quantity:
        raise BrokerOrderError("filled status requires full cumulative quantity")
    if event.status is OrderStatus.PARTIALLY_FILLED and not 0 < filled < order.quantity:
        raise BrokerOrderError("partial fill status requires a partial cumulative quantity")
    if event.status in {OrderStatus.ACKNOWLEDGED, OrderStatus.CANCEL_PENDING} and filled:
        raise BrokerOrderError("acknowledgement/cancel-pending event cannot add fills")
    price = event.average_fill_price
    if filled > 0 and price is None:
        price = order.average_fill_price
    if filled > 0 and price is None:
        raise BrokerOrderError("filled quantity requires an average fill price")
    if price is not None and (not math.isfinite(price) or price <= 0):
        raise BrokerOrderError("average fill price must be positive and finite")
    if (
        event.broker_order_id
        and order.broker_order_id
        and (event.broker_order_id != order.broker_order_id)
    ):
        raise BrokerOrderError("broker order id changed during lifecycle")
    if order.status is OrderStatus.CANCEL_PENDING and event.status is OrderStatus.CANCELLED:
        pass
    return replace(
        order,
        status=event.status,
        broker_order_id=event.broker_order_id or order.broker_order_id,
        cumulative_filled_quantity=filled,
        average_fill_price=price,
        last_event_at=event.occurred_at,
        reject_reason=event.reject_reason,
    )


class BrokerAdapter(Protocol):
    """Transport contract for a future broker-specific, separately certified adapter."""

    def submit_order(self, order: NormalizedOrder) -> NormalizedOrder:
        """Submit once using the idempotency key and return a normalized response."""

    def cancel_order(self, client_order_id: str) -> NormalizedOrder:
        """Request cancellation; cancellation is not final until broker confirmation."""

    def get_order(self, client_order_id: str) -> NormalizedOrder:
        """Fetch authoritative broker state for reconciliation."""
