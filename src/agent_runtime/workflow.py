"""Framework-neutral workflow graph contract for the governed agent runtime.

This module defines and validates a workflow plan. It deliberately does not
invoke models, activate disabled roles, connect brokers, or execute orders.
A LangGraph adapter can compile these nodes after provider and persistence
integrations have passed their own delivery gates.
"""

from dataclasses import dataclass
from typing import Literal

from src.agent_runtime.contracts import AgentTask, validate_task
from src.agent_runtime.registry import NOT_DEPLOYED_STATUSES, build_dispatch_plan

WORKFLOW_NODES = (
    "validate_task",
    "collect_evidence",
    "independent_review",
    "deterministic_risk",
    "human_approval",
    "paper_execution",
    "audit_finalize",
)


@dataclass(frozen=True)
class WorkflowPlan:
    task_id: str
    selected_agent_ids: tuple[str, ...]
    max_agent_calls: int
    nodes: tuple[str, ...] = WORKFLOW_NODES
    execution_mode: Literal["research", "paper"] = "research"
    live_execution_enabled: bool = False
    broker_order_authority: bool = False
    requires_human_approval: bool = True


def build_workflow_plan(task: AgentTask, registry: list[dict]) -> WorkflowPlan:
    """Create a bounded plan from explicitly requested canonical role IDs."""
    validate_task(task)
    if not task.required_roles:
        raise ValueError("At least one explicitly selected agent role is required")
    dispatch = build_dispatch_plan(
        registry,
        list(task.required_roles),
        max_agent_calls=task.max_agent_calls,
    )
    # Registry entries are non-deployed metadata. A plan is not permission to run them.
    if any(agent.get("status") not in NOT_DEPLOYED_STATUSES for agent in dispatch):
        raise ValueError("Disabled-by-default invariant violated")
    return WorkflowPlan(
        task_id=task.task_id,
        selected_agent_ids=tuple(agent["id"] for agent in dispatch),
        max_agent_calls=task.max_agent_calls,
        execution_mode=task.mode,
    )


def validate_workflow_plan(plan: WorkflowPlan) -> None:
    """Reject graph plans that weaken approval, paper-only, or agent authority gates."""
    if plan.nodes != WORKFLOW_NODES:
        raise ValueError("Workflow nodes/order do not match the governed graph contract")
    if plan.execution_mode not in {"research", "paper"}:
        raise ValueError("Unsupported workflow execution mode")
    if not plan.selected_agent_ids:
        raise ValueError("Workflow must select at least one agent")
    if len(plan.selected_agent_ids) > plan.max_agent_calls:
        raise ValueError("Workflow exceeds its agent-call budget")
    if len(set(plan.selected_agent_ids)) != len(plan.selected_agent_ids):
        raise ValueError("Workflow contains duplicate agent IDs")
    if any(
        not (
            isinstance(agent_id, str)
            and len(agent_id) == 7
            and agent_id.startswith("AAP-")
            and agent_id[4:].isdigit()
            and 1 <= int(agent_id[4:]) <= 500
        )
        for agent_id in plan.selected_agent_ids
    ):
        raise ValueError("Workflow contains a non-canonical agent ID")
    if plan.live_execution_enabled or plan.broker_order_authority:
        raise ValueError("Agent workflow cannot have live or broker-order authority")
    if not plan.requires_human_approval:
        raise ValueError("Human approval is mandatory before paper execution")
