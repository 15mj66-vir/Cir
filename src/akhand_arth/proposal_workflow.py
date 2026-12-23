"""Fail-closed proposal lifecycle; approval is not broker execution."""

from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum


class ProposalState(StrEnum):
    DRAFT = "draft"
    VALIDATED = "validated"
    AWAITING_HUMAN = "awaiting_human"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    INVALIDATED = "invalidated"


@dataclass(frozen=True)
class ProposalEvent:
    proposal_id: str
    previous_state: ProposalState
    new_state: ProposalState
    actor: str
    reason: str
    occurred_at: datetime


@dataclass(frozen=True)
class Proposal:
    proposal_id: str
    state: ProposalState = ProposalState.DRAFT
    events: tuple[ProposalEvent, ...] = ()


def transition_proposal(
    proposal: Proposal,
    new_state: ProposalState,
    *,
    actor: str,
    reason: str,
    risk_checks_passed: bool = False,
    human_decision: str | None = None,
) -> Proposal:
    """Apply one legal transition and append an immutable audit event.

    The APPROVED state records explicit human consent only. It deliberately does
    not invoke a broker, construct an order, or imply that execution is safe.
    """
    if not actor.strip() or not reason.strip():
        raise ValueError("actor and reason are required for auditability")

    allowed: dict[ProposalState, set[ProposalState]] = {
        ProposalState.DRAFT: {ProposalState.VALIDATED, ProposalState.INVALIDATED},
        ProposalState.VALIDATED: {ProposalState.AWAITING_HUMAN, ProposalState.INVALIDATED},
        ProposalState.AWAITING_HUMAN: {
            ProposalState.APPROVED,
            ProposalState.REJECTED,
            ProposalState.EXPIRED,
            ProposalState.INVALIDATED,
        },
        ProposalState.APPROVED: {ProposalState.INVALIDATED},
        ProposalState.REJECTED: set(),
        ProposalState.EXPIRED: set(),
        ProposalState.INVALIDATED: set(),
    }
    if new_state not in allowed[proposal.state]:
        raise ValueError(f"illegal proposal transition: {proposal.state} -> {new_state}")

    if new_state == ProposalState.VALIDATED and not risk_checks_passed:
        raise ValueError("proposal cannot validate until deterministic risk checks pass")
    if new_state == ProposalState.APPROVED and human_decision != "yes":
        raise ValueError("approval requires an explicit human Yes decision")
    if new_state == ProposalState.REJECTED and human_decision != "no":
        raise ValueError("rejection requires an explicit human No decision")
    if new_state in {ProposalState.APPROVED, ProposalState.REJECTED} and actor == "system":
        raise ValueError("system cannot impersonate the human approver")

    event = ProposalEvent(
        proposal_id=proposal.proposal_id,
        previous_state=proposal.state,
        new_state=new_state,
        actor=actor,
        reason=reason,
        occurred_at=datetime.now(UTC),
    )
    return Proposal(
        proposal_id=proposal.proposal_id,
        state=new_state,
        events=(*proposal.events, event),
    )
