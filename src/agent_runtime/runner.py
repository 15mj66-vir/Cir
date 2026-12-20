"""Fail-closed workflow runner with injected, testable service boundaries.

This runner is framework-neutral. It never calls a model or broker itself.
Agent execution, risk evaluation, approval UI, and paper broker adapters must
be injected by a separately reviewed integration layer.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from src.agent_runtime.workflow import WorkflowPlan, validate_workflow_plan


@dataclass
class WorkflowState:
    task_id: str
    selected_agent_ids: tuple[str, ...]
    evidence: list[dict[str, Any]] = field(default_factory=list)
    review: dict[str, Any] = field(default_factory=dict)
    risk: dict[str, Any] = field(default_factory=dict)
    approval: str = "not_requested"
    execution: dict[str, Any] = field(default_factory=dict)
    audit: list[dict[str, Any]] = field(default_factory=list)
    status: str = "initialized"


Handler = Callable[[WorkflowState], dict[str, Any]]
ApprovalHandler = Callable[[WorkflowState], bool]


@dataclass(frozen=True)
class WorkflowHandlers:
    collect_evidence: Handler
    independent_review: Handler
    deterministic_risk: Handler
    human_approval: ApprovalHandler
    paper_execution: Handler
    audit_finalize: Handler


def run_workflow(plan: WorkflowPlan, handlers: WorkflowHandlers) -> WorkflowState:
    """Run injected workflow services in order; fail closed at every authority gate."""
    validate_workflow_plan(plan)
    state = WorkflowState(
        task_id=plan.task_id,
        selected_agent_ids=plan.selected_agent_ids,
    )
    state.audit.append({"event": "workflow_started", "task_id": plan.task_id})
    try:
        evidence = handlers.collect_evidence(state)
        if not isinstance(evidence, dict) or evidence.get("ok") is not True:
            raise RuntimeError("Evidence collection did not return an explicit ok result")
        state.evidence = list(evidence.get("items", []))
        state.audit.append({"event": "evidence_collected", "count": len(state.evidence)})

        review = handlers.independent_review(state)
        if not isinstance(review, dict) or review.get("passed") is not True:
            raise RuntimeError("Independent review failed or was inconclusive")
        state.review = review
        state.audit.append({"event": "independent_review_passed"})

        risk = handlers.deterministic_risk(state)
        if not isinstance(risk, dict) or risk.get("allowed") is not True:
            raise RuntimeError("Risk gate denied or failed closed")
        state.risk = risk
        state.audit.append({"event": "risk_gate_passed"})

        if plan.execution_mode == "paper":
            approved = handlers.human_approval(state)
            if approved is not True:
                state.approval = "rejected"
                state.status = "approval_rejected"
                state.audit.append({"event": "human_approval_rejected"})
                return _finalize(state, handlers)
            state.approval = "approved"
            state.audit.append({"event": "human_approval_granted"})
            execution = handlers.paper_execution(state)
            if not isinstance(execution, dict) or execution.get("ok") is not True:
                raise RuntimeError("Paper execution failed or returned an ambiguous result")
            state.execution = execution
            state.audit.append({"event": "paper_execution_completed"})
        else:
            state.approval = "not_required_research_only"
            state.audit.append({"event": "research_only_no_execution"})

        state.status = "completed"
        return _finalize(state, handlers)
    except Exception as exc:
        state.status = "failed_closed"
        state.audit.append({"event": "workflow_failed_closed", "reason": str(exc)})
        try:
            handlers.audit_finalize(state)
        finally:
            raise


def _finalize(state: WorkflowState, handlers: WorkflowHandlers) -> WorkflowState:
    result = handlers.audit_finalize(state)
    if not isinstance(result, dict) or result.get("ok") is not True:
        state.status = "failed_closed"
        raise RuntimeError("Audit finalization failed")
    state.audit.append({"event": "audit_finalized"})
    return state
