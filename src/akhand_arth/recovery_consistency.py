"""Fail-closed reconciliation across durable paper order, audit and checkpoint stores."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from akhand_arth.market_data_circuit_breaker import (
    BreakerState,
    MarketDataCircuitBreaker,
)
from akhand_arth.paper_orders import SQLitePaperOrderLedger
from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint
from akhand_arth.protective_monitor import SQLiteProtectiveAudit


@dataclass(frozen=True)
class RecoveryConsistencyReport:
    ready: bool
    order_count: int
    open_position_count: int
    audit_event_count: int
    issues: tuple[str, ...]


def validate_recovery_consistency(
    *,
    ledger: SQLitePaperOrderLedger,
    checkpoint: SQLiteProtectiveCheckpoint,
    audit: SQLiteProtectiveAudit,
    breaker: MarketDataCircuitBreaker | None = None,
) -> RecoveryConsistencyReport:
    """Return readiness only when durable stores agree enough to resume paper monitoring."""
    issues: list[str] = []
    integrity = ledger.integrity_check()
    if not integrity["ok"]:
        issues.extend(integrity["issues"])

    orders = ledger.load_orders()
    order_ids = {order.order_id for order in orders}
    open_positions = [order for order in orders if order.open_quantity > 0]
    for order in orders:
        if not (0 <= order.exited_quantity <= order.filled_quantity <= order.quantity):
            issues.append("invalid quantity invariant: " + order.order_id)
        if order.open_quantity < 0:
            issues.append("negative open quantity: " + order.order_id)
        if order.status.value in {"stopped", "target_hit"} and order.open_quantity != 0:
            issues.append("protective exit status has remaining quantity: " + order.order_id)
        if order.filled_quantity > 0 and (
            order.average_entry_price is None or order.average_entry_price <= 0
        ):
            issues.append("filled order lacks a valid average entry price: " + order.order_id)
    checkpoint_state = checkpoint.load()
    if checkpoint_state.last_cycle_at is None:
        issues.append("protective checkpoint has no completed cycle")
    elif (
        checkpoint_state.last_cycle_at.tzinfo is None
        or checkpoint_state.last_cycle_at.utcoffset() is None
    ):
        issues.append("protective checkpoint timestamp is not timezone-aware")
    if checkpoint_state.recovery_required:
        issues.append("protective service recovery is still required")
    if checkpoint_state.last_outcome != "OK":
        issues.append("last protective service outcome is not OK")
    if breaker is not None and breaker.snapshot.state is not BreakerState.CLOSED:
        issues.append("market-data circuit breaker remains OPEN")

    audit_events = audit.list_events()
    for event in audit_events:
        if event["order_id"] not in order_ids:
            issues.append("protective audit references unknown order: " + event["order_id"])
            continue
        try:
            checked_at = datetime.fromisoformat(event["checked_at"])
            if checkpoint_state.last_cycle_at and checked_at > checkpoint_state.last_cycle_at:
                issues.append(
                    "protective audit is newer than service checkpoint: "
                    + event["order_id"]
                )
        except (TypeError, ValueError):
            issues.append("protective audit has invalid checked_at: " + event["order_id"])

    return RecoveryConsistencyReport(
        ready=not issues,
        order_count=len(orders),
        open_position_count=len(open_positions),
        audit_event_count=len(audit_events),
        issues=tuple(dict.fromkeys(issues)),
    )
