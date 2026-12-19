"""Typed, safety-first contracts for the Akhand Arth Param agent runtime."""
from dataclasses import dataclass, field
from typing import Any, Literal

@dataclass(frozen=True)
class AgentTask:
    task_id: str
    objective: str
    instrument: str | None = None
    timeframe: str | None = None
    evidence_refs: tuple[str, ...] = ()
    budget_tokens: int = 0

@dataclass(frozen=True)
class AgentResult:
    agent_id: str
    task_id: str
    conclusion: str
    confidence: float
    evidence_refs: tuple[str, ...] = ()
    assumptions: tuple[str, ...] = ()
    limitations: tuple[str, ...] = ()
    model_version: str = "deterministic-placeholder"
    status: Literal["ok", "insufficient_data", "error"] = "ok"

@dataclass(frozen=True)
class TradeProposal:
    proposal_id: str
    instrument: str
    side: Literal["BUY", "SELL"]
    entry: float
    invalidation: float
    quantity: int
    estimated_total_cost: float
    estimated_worst_case_loss: float
    evidence_refs: tuple[str, ...] = ()
    approval_required: bool = True
    execution_mode: Literal["paper"] = "paper"

@dataclass(frozen=True)
class RiskDecision:
    allowed: bool
    reasons: tuple[str, ...]
    policy_version: str
    max_planned_loss: float

@dataclass
class WorkflowTrace:
    correlation_id: str
    selected_agents: list[str] = field(default_factory=list)
    completed_agents: list[str] = field(default_factory=list)
    disagreements: list[str] = field(default_factory=list)
    audit_events: list[dict[str, Any]] = field(default_factory=list)
