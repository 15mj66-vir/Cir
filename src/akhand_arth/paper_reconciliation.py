"""Explicit paper-simulator bridge into the broker-observation ledger.

This adapter records simulated PaperBroker state only. It never contacts a broker,
submits/cancels orders, or marks paper observations as live broker confirmations.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from datetime import datetime

from .broker_reconciliation import (
    BrokerOrderEvent,
    BrokerOrderRecord,
    ReconciledOrderStatus,
    ReconciliationResult,
)
from .broker_reconciliation_store import SqliteBrokerReconciliationStore
from .paper import Order, OrderState

_PAPER_STATUS = {
    OrderState.OPEN: ReconciledOrderStatus.ACKNOWLEDGED,
    OrderState.PARTIAL: ReconciledOrderStatus.PARTIALLY_FILLED,
    OrderState.FILLED: ReconciledOrderStatus.FILLED,
    OrderState.CANCELLED: ReconciledOrderStatus.CANCELLED,
}


class PaperReconciliationAdapter:
    """Translate a PaperBroker order snapshot into idempotent paper-only events."""

    def __init__(
        self,
        store: SqliteBrokerReconciliationStore,
        clock: Callable[[], datetime],
    ) -> None:
        self._store = store
        self._clock = clock

    def observe(self, order: Order) -> ReconciliationResult:
        """Persist the current simulated state; repeated snapshots are idempotent."""
        client_order_id = order.key
        broker_order_id = f"paper:{order.key}"
        record = self._store.get(client_order_id)
        if record is None:
            self._store.register(
                BrokerOrderRecord(
                    client_order_id=client_order_id,
                    broker_order_id=broker_order_id,
                    requested_units=order.units,
                )
            )
        else:
            if (
                record.broker_order_id != broker_order_id
                or record.requested_units != order.units
            ):
                raise ValueError("paper order does not match its reconciliation record")

        status = _PAPER_STATUS[order.state]
        fingerprint = (
            f"{order.key}|{order.state.value}|{order.filled:.12g}|{order.average:.12g}"
        )
        event_id = "paper-" + hashlib.sha256(fingerprint.encode()).hexdigest()
        event = BrokerOrderEvent(
            event_id=event_id,
            broker_order_id=broker_order_id,
            status=status,
            cumulative_filled_units=order.filled,
            average_fill_price=order.average if order.filled else 0,
            event_at=self._clock(),
        )
        return self._store.apply(client_order_id, event)
