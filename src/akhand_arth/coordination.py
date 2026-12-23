"""Deterministic coordination of specialist findings; never an execution interface."""

from dataclasses import dataclass

from .contracts import AgentFinding


@dataclass(frozen=True)
class CoordinationReport:
    """A review packet for a human, not a trading or order instruction."""

    accepted_findings: tuple[AgentFinding, ...]
    rejected_agent_ids: tuple[str, ...]
    quorum_met: bool
    independent_agent_count: int
    status: str


def coordinate_findings(
    findings: list[AgentFinding], *, minimum_independent_agents: int = 2
) -> CoordinationReport:
    """Validate advisory-only findings and require unique-agent quorum.

    This function deliberately does not rank trades, size positions, create orders,
    or infer approval. Human approval remains a separate mandatory workflow.
    """
    if minimum_independent_agents < 1:
        raise ValueError("minimum_independent_agents must be at least 1")

    accepted: list[AgentFinding] = []
    rejected: list[str] = []
    seen: set[str] = set()
    for finding in findings:
        if finding.agent_id in seen or not finding.advisory_only:
            rejected.append(finding.agent_id)
            continue
        seen.add(finding.agent_id)
        accepted.append(finding)

    quorum = len(accepted) >= minimum_independent_agents
    return CoordinationReport(
        accepted_findings=tuple(accepted),
        rejected_agent_ids=tuple(rejected),
        quorum_met=quorum,
        independent_agent_count=len(accepted),
        status="review_ready" if quorum else "insufficient_independent_review",
    )
