import pytest

from akhand_arth.proposal_workflow import (
    Proposal,
    ProposalState,
    transition_proposal,
)


def validated_proposal() -> Proposal:
    proposal = Proposal("proposal-001")
    proposal = transition_proposal(
        proposal,
        ProposalState.VALIDATED,
        actor="risk-engine",
        reason="risk and data checks passed",
        risk_checks_passed=True,
    )
    return transition_proposal(
        proposal,
        ProposalState.AWAITING_HUMAN,
        actor="workflow",
        reason="ready for explicit human decision",
    )


def test_explicit_human_yes_is_audited_but_does_not_execute():
    approved = transition_proposal(
        validated_proposal(),
        ProposalState.APPROVED,
        actor="human-operator",
        reason="operator approved proposal",
        human_decision="yes",
    )
    assert approved.state == ProposalState.APPROVED
    assert len(approved.events) == 3
    assert approved.events[-1].actor == "human-operator"


def test_system_cannot_approve_for_human():
    with pytest.raises(ValueError, match="cannot impersonate"):
        transition_proposal(
            validated_proposal(),
            ProposalState.APPROVED,
            actor="system",
            reason="automatic",
            human_decision="yes",
        )


def test_risk_failure_blocks_validation():
    with pytest.raises(ValueError, match="risk checks"):
        transition_proposal(
            Proposal("proposal-002"),
            ProposalState.VALIDATED,
            actor="risk-engine",
            reason="risk failed",
            risk_checks_passed=False,
        )


def test_missing_human_yes_or_no_fails_closed():
    with pytest.raises(ValueError, match="explicit human Yes"):
        transition_proposal(
            validated_proposal(),
            ProposalState.APPROVED,
            actor="human-operator",
            reason="ambiguous response",
        )
    with pytest.raises(ValueError, match="explicit human No"):
        transition_proposal(
            validated_proposal(),
            ProposalState.REJECTED,
            actor="human-operator",
            reason="ambiguous response",
        )


def test_terminal_rejection_cannot_be_reopened():
    rejected = transition_proposal(
        validated_proposal(),
        ProposalState.REJECTED,
        actor="human-operator",
        reason="operator declined",
        human_decision="no",
    )
    with pytest.raises(ValueError, match="illegal proposal transition"):
        transition_proposal(
            rejected,
            ProposalState.AWAITING_HUMAN,
            actor="workflow",
            reason="attempt reopen",
        )


def test_audit_actor_and_reason_are_mandatory():
    with pytest.raises(ValueError, match="actor and reason"):
        transition_proposal(
            Proposal("proposal-003"),
            ProposalState.INVALIDATED,
            actor="",
            reason="missing actor",
        )
