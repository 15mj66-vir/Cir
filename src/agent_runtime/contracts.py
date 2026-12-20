"""Typed, safety-first contracts for the Akhand Arth Param agent runtime."""

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal
from uuid import UUID


@dataclass(frozen=True)
class AgentTask:
    task_id: str
    objective: str
    instrument: str | None = None
    timeframe: str | None = None
    evidence_refs: tuple[str, ...] = ()
    budget_tokens: int = 0
    market: Literal["NSE", "BSE", "MCX", "CRYPTO", "FOREX", "GLOBAL"] = "NSE"
    data_snapshot_id: str = ""
    required_roles: tuple[str, ...] = ()
    mode: Literal["research", "paper"] = "research"
    deadline_ms: int = 15000
    max_agent_calls: int = 12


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
    role_version: str = "1.0.0"
    input_hash: str = ""
    data_as_of: str = ""
    decision: Literal["LONG", "SHORT", "NEUTRAL", "NO_TRADE", "INSUFFICIENT_DATA"] = "NO_TRADE"
    risks: tuple[str, ...] = ()
    source_refs: tuple[str, ...] = ()
    output_schema_version: str = "1.0.0"
    created_at: str = ""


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


def validate_task(task: AgentTask) -> None:
    """Validate task envelope constraints before dispatch; raises ValueError on failure."""
    try:
        UUID(task.task_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("task_id must be a UUID") from exc
    if (
        not isinstance(task.objective, str)
        or not task.objective.strip()
        or not isinstance(task.data_snapshot_id, str)
        or not task.data_snapshot_id.strip()
    ):
        raise ValueError("objective and data_snapshot_id are required")
    if task.market not in {"NSE", "BSE", "MCX", "CRYPTO", "FOREX", "GLOBAL"}:
        raise ValueError("unsupported market")
    if task.instrument is not None and (
        not isinstance(task.instrument, str) or not task.instrument.strip()
    ):
        raise ValueError("instrument must be a non-empty string when supplied")
    if task.timeframe is not None and (
        not isinstance(task.timeframe, str) or not task.timeframe.strip()
    ):
        raise ValueError("timeframe must be a non-empty string when supplied")
    if task.mode not in {"research", "paper"}:
        raise ValueError("unsupported execution mode")
    if task.deadline_ms < 100 or task.deadline_ms > 120000:
        raise ValueError("deadline_ms must be between 100 and 120000")
    if task.max_agent_calls < 1 or task.max_agent_calls > 50:
        raise ValueError("max_agent_calls must be between 1 and 50")
    if len(task.required_roles) > task.max_agent_calls:
        raise ValueError("required_roles exceeds max_agent_calls")
    if len(task.required_roles) != len(set(task.required_roles)):
        raise ValueError("required_roles must be unique")
    if any(
        not isinstance(role, str)
        or not re.fullmatch(r"AAP-\d{3}", role)
        or not 1 <= int(role[4:]) <= 500
        for role in task.required_roles
    ):
        raise ValueError("required_roles must use canonical AAP-001..AAP-500 IDs")
    if task.budget_tokens < 0:
        raise ValueError("budget_tokens cannot be negative")


def validate_result(result: AgentResult) -> None:
    """Validate agent evidence envelope; agent output never grants execution authority."""
    if not re.fullmatch(r"AAP-\d{3}", result.agent_id) or not 1 <= int(result.agent_id[4:]) <= 500:
        raise ValueError("agent_id must use a canonical AAP-001..AAP-500 ID")
    try:
        UUID(result.task_id)
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValueError("task_id must be a UUID") from exc
    if not 0.0 <= result.confidence <= 1.0:
        raise ValueError("confidence must be between 0 and 1")
    if not re.fullmatch(r"\d+\.\d+\.\d+", result.role_version):
        raise ValueError("role_version must use semantic version format")
    if result.input_hash and not re.fullmatch(r"[a-f0-9]{64}", result.input_hash):
        raise ValueError("input_hash must be a lowercase SHA-256 digest")
    for field_name, timestamp in (
        ("data_as_of", result.data_as_of),
        ("created_at", result.created_at),
    ):
        if not timestamp:
            raise ValueError(f"{field_name} is required")
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{field_name} must be ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{field_name} must include a timezone")
    if result.output_schema_version != "1.0.0":
        raise ValueError("unsupported output schema version")
    if not result.conclusion.strip():
        raise ValueError("conclusion cannot be empty")
