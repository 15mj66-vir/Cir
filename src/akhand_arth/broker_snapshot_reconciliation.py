"""Read-only reconciliation of persisted broker orders against an authoritative snapshot."""
from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Iterable
from datetime import datetime

from akhand_arth.broker_event_processor import SQLiteBrokerEventProcessor
from akhand_arth.broker_order_lifecycle import NormalizedOrder


@dataclass(frozen=True)
class BrokerSnapshotReconciliation:
    """Evidence report; discrepancies never mutate local order or cursor state."""

    consistent: bool
    local_order_count: int
    broker_order_count: int
    issues: tuple[str, ...]
    verified_stream_id: str | None = None
    verified_sequence: int | None = None


def reconcile_broker_snapshot(
    *,
    processor: SQLiteBrokerEventProcessor,
    broker_orders: Iterable[NormalizedOrder],
    stream_id: str | None = None,
    broker_sequence: int | None = None,
) -> BrokerSnapshotReconciliation:
    """Compare local normalized state with a broker snapshot without applying repairs."""
    if (stream_id is None) != (broker_sequence is None):
        raise ValueError("stream ID and broker sequence must be supplied together")
    if stream_id is not None:
        if not stream_id.strip():
            raise ValueError("stream ID is required")
        if isinstance(broker_sequence, bool) or not isinstance(broker_sequence, int):
            raise ValueError("broker sequence must be an integer")
        if broker_sequence < 0:
            raise ValueError("broker sequence must be non-negative")

    snapshot = list(broker_orders)
    broker_by_id: dict[str, NormalizedOrder] = {}
    issues: list[str] = []
    for order in snapshot:
        if order.client_order_id in broker_by_id:
            issues.append("duplicate broker snapshot client order ID: " + order.client_order_id)
        broker_by_id[order.client_order_id] = order

    local_orders = processor.list_orders()
    local_by_id = {order.client_order_id: order for order in local_orders}
    for order_id in sorted(set(local_by_id) - set(broker_by_id)):
        issues.append("local order missing from broker snapshot: " + order_id)
    for order_id in sorted(set(broker_by_id) - set(local_by_id)):
        issues.append("broker snapshot contains unknown local order: " + order_id)

    fields = (
        "idempotency_key",
        "instrument_id",
        "side",
        "quantity",
        "status",
        "broker_order_id",
        "cumulative_filled_quantity",
        "average_fill_price",
        "reject_reason",
    )
    for order_id in sorted(set(local_by_id) & set(broker_by_id)):
        local = local_by_id[order_id]
        broker = broker_by_id[order_id]
        for field in fields:
            if getattr(local, field) != getattr(broker, field):
                issues.append(f"order {order_id} snapshot mismatch: {field}")

    return BrokerSnapshotReconciliation(
        consistent=not issues,
        local_order_count=len(local_orders),
        broker_order_count=len(snapshot),
        issues=tuple(issues),
        verified_stream_id=stream_id if not issues else None,
        verified_sequence=broker_sequence if not issues else None,
    )


def reinitialize_stream_from_verified_snapshot(
    *,
    processor: SQLiteBrokerEventProcessor,
    report: BrokerSnapshotReconciliation,
    confirmed_by: str,
    confirmed_at: datetime,
) -> None:
    """Explicitly reset a stream cursor only after a clean report and operator confirmation."""
    if not report.consistent:
        raise ValueError("cannot reinitialize stream from an inconsistent broker snapshot")
    if report.verified_stream_id is None or report.verified_sequence is None:
        raise ValueError("reconciliation report has no verified stream checkpoint")
    if not confirmed_by.strip():
        raise ValueError("operator confirmation identity is required")
    if confirmed_at.tzinfo is None or confirmed_at.utcoffset() is None:
        raise ValueError("confirmation timestamp must be timezone-aware")
    processor.reinitialize_stream_cursor(
        report.verified_stream_id,
        sequence=report.verified_sequence,
        observed_at=confirmed_at,
        confirmed_by=confirmed_by,
    )
