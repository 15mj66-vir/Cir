"""Broker-neutral order-event reconciliation primitives.

This module records/reduces broker observations only. It does not submit, cancel,
or modify broker orders. Unknown or contradictory states fail closed.
"""

from __future__ import annotations

from enum import StrEnum

from pydantic import AwareDatetime, Field, model_validator

from .contracts import Contract


class ReconciledOrderStatus(StrEnum):
    SUBMIT_PENDING = "submit_pending"
    ACKNOWLEDGED = "acknowledged"
    PARTIALLY_FILLED = "partially_filled"
    FILLED = "filled"
    CANCEL_PENDING = "cancel_pending"
    CANCELLED = "cancelled"
    REJECTED = "rejected"
    UNKNOWN = "unknown"


class BrokerOrderRecord(Contract):
    client_order_id: str = Field(min_length=1, max_length=128)
    broker_order_id: str | None = Field(default=None, min_length=1, max_length=128)
    requested_units: float = Field(gt=0)
    status: ReconciledOrderStatus = ReconciledOrderStatus.SUBMIT_PENDING
    cumulative_filled_units: float = Field(default=0, ge=0)
    average_fill_price: float = Field(default=0, ge=0)
    last_event_at: AwareDatetime | None = None
    last_event_id: str | None = None
    reconciliation_required: bool = False

    @model_validator(mode="after")
    def validate_fill_state(self) -> BrokerOrderRecord:
        if self.cumulative_filled_units > self.requested_units:
            raise ValueError("cumulative fills exceed requested units")
        if (self.cumulative_filled_units == 0) != (self.average_fill_price == 0):
            raise ValueError("average fill price must be zero exactly when no units are filled")
        if self.status is ReconciledOrderStatus.FILLED and (
            self.cumulative_filled_units != self.requested_units
        ):
            raise ValueError("filled status requires all requested units")
        if self.status is ReconciledOrderStatus.PARTIALLY_FILLED and not (
            0 < self.cumulative_filled_units < self.requested_units
        ):
            raise ValueError("partial status requires a partial cumulative fill")
        return self


class BrokerOrderEvent(Contract):
    event_id: str = Field(min_length=1, max_length=128)
    broker_order_id: str = Field(min_length=1, max_length=128)
    status: ReconciledOrderStatus
    cumulative_filled_units: float = Field(ge=0)
    average_fill_price: float = Field(default=0, ge=0)
    event_at: AwareDatetime

    @model_validator(mode="after")
    def validate_fill_pair(self) -> BrokerOrderEvent:
        if (self.cumulative_filled_units == 0) != (self.average_fill_price == 0):
            raise ValueError("average fill price must be zero exactly when no units are filled")
        return self


class ReconciliationResult(Contract):
    accepted: bool
    duplicate: bool = False
    requires_kill_switch: bool = False
    reason: str | None = None
    record: BrokerOrderRecord


TERMINAL = {
    ReconciledOrderStatus.FILLED,
    ReconciledOrderStatus.CANCELLED,
    ReconciledOrderStatus.REJECTED,
}


def mark_observation_timeout(record: BrokerOrderRecord) -> BrokerOrderRecord:
    """An uncertain broker response is never treated as a rejection or safe retry."""
    if record.status in TERMINAL:
        return record
    return record.model_copy(
        update={"status": ReconciledOrderStatus.UNKNOWN, "reconciliation_required": True}
    )


def request_cancel(record: BrokerOrderRecord) -> BrokerOrderRecord:
    """Record cancel intent only; no broker cancel request is sent by this function."""
    if record.status in TERMINAL:
        return record
    return record.model_copy(
        update={"status": ReconciledOrderStatus.CANCEL_PENDING, "reconciliation_required": True}
    )


def apply_broker_event(
    record: BrokerOrderRecord,
    event: BrokerOrderEvent,
    *,
    seen_event_ids: frozenset[str] = frozenset(),
) -> ReconciliationResult:
    """Apply a broker observation, rejecting stale or contradictory state transitions."""
    if event.event_id in seen_event_ids:
        return ReconciliationResult(accepted=True, duplicate=True, record=record)
    if record.broker_order_id and record.broker_order_id != event.broker_order_id:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="broker order ID mismatch",
            record=record,
        )
    if record.status in TERMINAL:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="event received after terminal order state",
            record=record,
        )
    if event.cumulative_filled_units < record.cumulative_filled_units:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="cumulative fill quantity moved backwards",
            record=record,
        )
    if event.cumulative_filled_units > record.requested_units:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="broker reports fills above requested quantity",
            record=record,
        )
    if record.last_event_at and event.event_at < record.last_event_at:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="broker event timestamp moved backwards",
            record=record,
        )
    if event.status is ReconciledOrderStatus.FILLED and (
        event.cumulative_filled_units != record.requested_units
    ):
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="filled status does not match requested quantity",
            record=record,
        )
    if event.status is ReconciledOrderStatus.PARTIALLY_FILLED and not (
        0 < event.cumulative_filled_units < record.requested_units
    ):
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="partial-fill status has invalid cumulative quantity",
            record=record,
        )
    if record.status is ReconciledOrderStatus.CANCEL_PENDING and event.status not in {
        ReconciledOrderStatus.CANCEL_PENDING,
        ReconciledOrderStatus.CANCELLED,
        ReconciledOrderStatus.PARTIALLY_FILLED,
        ReconciledOrderStatus.FILLED,
        ReconciledOrderStatus.UNKNOWN,
    }:
        return ReconciliationResult(
            accepted=False,
            requires_kill_switch=True,
            reason="contradictory event after cancel request",
            record=record,
        )
    updated = record.model_copy(
        update={
            "broker_order_id": event.broker_order_id,
            "status": event.status,
            "cumulative_filled_units": event.cumulative_filled_units,
            "average_fill_price": event.average_fill_price,
            "last_event_at": event.event_at,
            "last_event_id": event.event_id,
            "reconciliation_required": event.status is ReconciledOrderStatus.UNKNOWN,
        }
    )
    return ReconciliationResult(accepted=True, record=updated)
