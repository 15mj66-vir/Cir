"""Typed contracts shared by agents and deterministic control services."""
from __future__ import annotations

from datetime import datetime, timezone
from enum import StrEnum
from pydantic import BaseModel, ConfigDict, Field


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class AgentStatus(StrEnum):
    READY = "ready"
    RUNNING = "running"
    DEGRADED = "degraded"
    DISABLED = "disabled"


class AgentTask(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: str
    objective: str
    instrument: str | None = None
    context: dict = Field(default_factory=dict)
    created_at: datetime = Field(default_factory=utc_now)


class AgentFinding(BaseModel):
    model_config = ConfigDict(extra="forbid")
    agent_id: str
    summary: str
    evidence: list[str] = Field(default_factory=list)
    assumptions: list[str] = Field(default_factory=list)
    confidence: float = Field(ge=0.0, le=1.0)
    advisory_only: bool = True
    created_at: datetime = Field(default_factory=utc_now)


class RiskRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    capital: float = Field(gt=0)
    risk_fraction: float = Field(default=0.005, gt=0, le=0.005)
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    quantity_multiplier: float = Field(default=1.0, gt=0, description="Lot/contract multiplier")
    estimated_round_trip_cost: float = Field(default=0.0, ge=0)


class RiskDecision(BaseModel):
    allowed: bool
    max_planned_loss: float
    estimated_loss: float
    quantity: int
    reasons: list[str] = Field(default_factory=list)
    advisory_findings_count: int = 0


class ApprovalDecision(StrEnum):
    YES = "yes"
    NO = "no"


class ApprovalRecord(BaseModel):
    model_config = ConfigDict(extra="forbid")
    proposal_id: str
    decision: ApprovalDecision
    approver: str
    approved_at: datetime = Field(default_factory=utc_now)

