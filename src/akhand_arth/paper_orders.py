"""Paper-only order lifecycle and deterministic stop/target simulation."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import uuid4


class OrderLifecycleError(RuntimeError):
    "Raised when a paper order transition is invalid."


class PaperOrderStatus(StrEnum):
    PENDING = "pending"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    STOPPED = "stopped"
    TARGET_HIT = "target_hit"


@dataclass(frozen=True)
class PaperOrderEvent:
    event_id: str
    order_id: str
    event_type: str
    timestamp: datetime
    quantity: int
    price: float | None = None
    reason: str | None = None


@dataclass
class PaperOrder:
    order_id: str
    proposal_id: str
    instrument: str
    side: str
    quantity: int
    stop_price: float
    target_price: float | None
    status: PaperOrderStatus = PaperOrderStatus.PENDING
    filled_quantity: int = 0
    exited_quantity: int = 0
    average_entry_price: float | None = None
    average_exit_price: float | None = None
    events: list[PaperOrderEvent] = field(default_factory=list)

    @property
    def open_quantity(self) -> int:
        return self.filled_quantity - self.exited_quantity


class PaperOrderLifecycle:
    """In-memory paper order state machine. No broker or exchange calls."""

    def __init__(self) -> None:
        self.orders: dict[str, PaperOrder] = {}

    @staticmethod
    def _timestamp(value: datetime) -> None:
        if value.tzinfo is None:
            raise OrderLifecycleError("timezone-aware timestamp required")

    def _event(
        self, order: PaperOrder, event_type: str, at: datetime,
        quantity: int, price: float | None = None, reason: str | None = None,
    ) -> PaperOrderEvent:
        event = PaperOrderEvent(
            event_id=str(uuid4()), order_id=order.order_id,
            event_type=event_type, timestamp=at, quantity=quantity,
            price=price, reason=reason,
        )
        order.events.append(event)
        return event

    def place(
        self, *, proposal_id: str, instrument: str, side: str,
        quantity: int, stop_price: float, target_price: float | None,
        at: datetime,
    ) -> PaperOrder:
        self._timestamp(at)
        if not proposal_id or not instrument:
            raise OrderLifecycleError("proposal_id and instrument are required")
        if side not in {"buy", "sell"}:
            raise OrderLifecycleError("side must be buy or sell")
        if quantity <= 0 or stop_price <= 0:
            raise OrderLifecycleError("quantity and stop_price must be positive")
        if target_price is not None and target_price <= 0:
            raise OrderLifecycleError("target_price must be positive")
        if target_price is not None:
            invalid_target = target_price <= stop_price if side == "buy" else target_price >= stop_price
            if invalid_target:
                raise OrderLifecycleError("target must be beyond stop in profit direction")
        order = PaperOrder(
            order_id=str(uuid4()), proposal_id=proposal_id, instrument=instrument,
            side=side, quantity=quantity, stop_price=stop_price,
            target_price=target_price,
        )
        self.orders[order.order_id] = order
        self._event(order, "placed", at, quantity, reason="paper simulation only")
        return order

    def fill(
        self, order_id: str, *, quantity: int, price: float, at: datetime,
    ) -> PaperOrder:
        self._timestamp(at)
        order = self._get(order_id)
        if order.status not in {PaperOrderStatus.PENDING, PaperOrderStatus.PARTIALLY_FILLED}:
            raise OrderLifecycleError("order cannot be filled in its current state")
        if quantity <= 0 or order.filled_quantity + quantity > order.quantity:
            raise OrderLifecycleError("fill quantity exceeds remaining order quantity")
        if price <= 0:
            raise OrderLifecycleError("fill price must be positive")
        old_value = (order.average_entry_price or 0.0) * order.filled_quantity
        order.filled_quantity += quantity
        order.average_entry_price = (old_value + price * quantity) / order.filled_quantity
        order.status = (
            PaperOrderStatus.FILLED
            if order.filled_quantity == order.quantity
            else PaperOrderStatus.PARTIALLY_FILLED
        )
        self._event(order, "fill", at, quantity, price)
        return order

    def cancel(self, order_id: str, *, at: datetime, reason: str = "operator_cancel") -> PaperOrder:
        self._timestamp(at)
        order = self._get(order_id)
        if order.status not in {PaperOrderStatus.PENDING, PaperOrderStatus.PARTIALLY_FILLED}:
            raise OrderLifecycleError("only pending or partially filled orders can be cancelled")
        order.status = PaperOrderStatus.CANCELLED
        self._event(order, "cancelled", at, order.quantity - order.filled_quantity, reason=reason)
        return order

    def reject(self, order_id: str, *, at: datetime, reason: str) -> PaperOrder:
        self._timestamp(at)
        order = self._get(order_id)
        if order.status is not PaperOrderStatus.PENDING:
            raise OrderLifecycleError("only pending orders can be rejected")
        if not reason:
            raise OrderLifecycleError("rejection reason is required")
        order.status = PaperOrderStatus.REJECTED
        self._event(order, "rejected", at, order.quantity, reason=reason)
        return order

    def mark_price(self, order_id: str, *, price: float, at: datetime) -> PaperOrder:
        self._timestamp(at)
        order = self._get(order_id)
        if price <= 0:
            raise OrderLifecycleError("mark price must be positive")
        if order.open_quantity <= 0 or order.status not in {
            PaperOrderStatus.FILLED, PaperOrderStatus.PARTIALLY_FILLED
        }:
            return order
        stop_hit = price <= order.stop_price if order.side == "buy" else price >= order.stop_price
        target_hit = (
            order.target_price is not None
            and (price >= order.target_price if order.side == "buy" else price <= order.target_price)
        )
        if not stop_hit and not target_hit:
            return order
        quantity = order.open_quantity
        order.exited_quantity += quantity
        order.average_exit_price = price
        order.status = PaperOrderStatus.STOPPED if stop_hit else PaperOrderStatus.TARGET_HIT
        event_type = "stop_triggered" if stop_hit else "target_triggered"
        self._event(order, event_type, at, quantity, price)
        return order

    def _get(self, order_id: str) -> PaperOrder:
        try:
            return self.orders[order_id]
        except KeyError as exc:
            raise OrderLifecycleError("unknown paper order") from exc
