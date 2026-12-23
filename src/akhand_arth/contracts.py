"""Typed contracts shared by agents and deterministic control services."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any, Literal

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

MAX_RISK_FRACTION = 0.005


def utc_now() -> datetime:
    return datetime.now(UTC)


class Contract(BaseModel):
    """Immutable, strict about unknown fields, and never NaN or infinite."""

    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class AgentStatus(StrEnum):
    READY = "ready"
    RUNNING = "running"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class Side(StrEnum):
    BUY = "buy"
    SELL = "sell"


class Stance(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"
    ABSTAIN = "abstain"


class DepartmentTaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    EXPIRED = "expired"


class DepartmentTaskEnvelope(Contract):
    """Versioned, traceable hand-off contract shared by department workers."""

    task_id: str = Field(min_length=1, max_length=128)
    department_id: str = Field(min_length=1, max_length=80)
    correlation_id: str = Field(min_length=1, max_length=128)
    schema_version: Literal[1] = 1
    source_refs: list[str] = Field(default_factory=list, max_length=100)
    created_at: AwareDatetime = Field(default_factory=utc_now)
    expires_at: AwareDatetime
    status: DepartmentTaskStatus = DepartmentTaskStatus.QUEUED
    payload: dict[str, Any]

    @model_validator(mode="after")
    def validate_envelope(self) -> DepartmentTaskEnvelope:
        if self.expires_at <= self.created_at:
            raise ValueError("task expiry must be later than creation")
        if any(not ref or len(ref) > 512 for ref in self.source_refs):
            raise ValueError("source references must contain 1 to 512 characters")
        try:
            json.dumps(self.payload, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValueError("task payload must contain finite JSON-compatible values") from exc
        return self


class TaskStatus(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class RoutedTaskEnvelope(Contract):
    """Versioned cross-department hand-off with traceable provenance."""

    department_id: str = Field(min_length=1, max_length=100)
    task_id: str = Field(min_length=1, max_length=128)
    correlation_id: str = Field(min_length=1, max_length=128)
    schema_version: str = Field(default="1.0", pattern=r"^\d+\.\d+$")
    source_refs: list[str] = Field(default_factory=list, max_length=100)
    created_at: AwareDatetime = Field(default_factory=utc_now)
    expires_at: AwareDatetime
    status: TaskStatus = TaskStatus.QUEUED
    payload: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def expiry_after_creation(self) -> RoutedTaskEnvelope:
        if self.expires_at <= self.created_at:
            raise ValueError("expires_at must be later than created_at")
        return self


class AgentTask(Contract):
    task_id: str
    objective: str
    instrument: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    created_at: AwareDatetime = Field(default_factory=utc_now)


class AgentFinding(Contract):
    agent_id: str
    summary: str
    stance: Stance = Stance.ABSTAIN
    veto: bool = False
    evidence: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    advisory_only: Literal[True] = True
    created_at: AwareDatetime = Field(default_factory=utc_now)


class RiskRequest(Contract):
    capital: float = Field(gt=0)
    risk_fraction: float = Field(default=MAX_RISK_FRACTION, gt=0, le=MAX_RISK_FRACTION)
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    side: Side | None = None
    quantity_multiplier: float = Field(default=1.0, gt=0, description="Units per lot/contract")
    estimated_round_trip_cost: float | None = Field(
        default=None, ge=0, description="Fixed cost per trade. Missing means DENY."
    )
    estimated_cost_per_unit: float = Field(
        default=0.0, ge=0, description="Slippage, taxes and fees that grow with quantity"
    )


class RiskDecision(Contract):
    allowed: bool
    max_planned_loss: float
    estimated_loss: float
    quantity: int = Field(description="Number of lots/contracts, not units")
    units: float = 0.0
    reasons: list[str] = Field(default_factory=list)
    advisory_findings_count: int = 0


class TradeProposal(Contract):
    """Everything the human approves. Any change gives a different hash."""

    proposal_id: str
    instrument: str
    side: Side
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    lots: int = Field(gt=0)
    lot_size: float = Field(gt=0)
    estimated_loss: float = Field(gt=0)
    strategy: str
    strategy_version: str
    expires_at: AwareDatetime
    execution_mode: Literal["paper"] = "paper"

    @model_validator(mode="after")
    def stop_on_losing_side(self) -> TradeProposal:
        wrong = (
            self.stop_price >= self.entry_price
            if self.side is Side.BUY
            else self.stop_price <= self.entry_price
        )
        if wrong:
            raise ValueError("stop must be on the losing side of entry")
        return self

    @property
    def digest(self) -> str:
        body = json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(body.encode()).hexdigest()


class ApprovalDecision(StrEnum):
    YES = "yes"
    NO = "no"


class ApprovalRecord(Contract):
    proposal_id: str
    proposal_hash: str
    decision: ApprovalDecision
    approver: str = Field(min_length=1)
    approved_at: AwareDatetime = Field(default_factory=utc_now)
