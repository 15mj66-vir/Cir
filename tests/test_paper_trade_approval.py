from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_trade_approval import (
    ApprovalDecision,
    create_paper_trade_approval_request,
    record_paper_trade_decision,
)


def proposal():
    allocation = SimpleNamespace(
        allowed=True,
        capital=2_000_000,
        allocations={
            "NIFTY": SimpleNamespace(
                allocation_amount=300_000,
                planned_risk_amount=1_500,
            )
        },
    )
    return SimpleNamespace(
        execution_mode="paper_only",
        approval_required=True,
        readiness_passed=True,
        analytics_converged=True,
        risk_guardian_passed=True,
        risk_guardian_report=None,
        allocation=allocation,
        reconciliation_report_ids={"NIFTY": "report-1"},
        dataset_batch_ids={"NIFTY": ("batch-1",)},
    )


def test_yes_records_authorization_without_execution():
    item = create_paper_trade_approval_request(proposal(), asset="NIFTY")
    receipt = record_paper_trade_decision(
        item,
        ApprovalDecision.YES,
        expected_proposal_fingerprint=item.proposal_fingerprint,
        decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
    )
    assert receipt.authorized
    assert receipt.decision is ApprovalDecision.YES
    assert receipt.executed is False
    assert receipt.execution_mode == "paper_only"


def test_no_records_decline_without_authorization():
    item = create_paper_trade_approval_request(proposal(), asset="NIFTY")
    receipt = record_paper_trade_decision(
        item,
        "NO",
        expected_proposal_fingerprint=item.proposal_fingerprint,
        decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
    )
    assert not receipt.authorized
    assert receipt.decision is ApprovalDecision.NO
    assert receipt.executed is False


def test_changed_proposal_invalidates_old_approval_request():
    item = create_paper_trade_approval_request(proposal(), asset="NIFTY")
    with pytest.raises(ValueError, match="proposal changed"):
        record_paper_trade_decision(
            item,
            "YES",
            expected_proposal_fingerprint="different-proposal",
            decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
        )


def test_only_explicit_yes_or_no_is_accepted():
    item = create_paper_trade_approval_request(proposal(), asset="NIFTY")
    with pytest.raises(ValueError, match="exactly YES or NO"):
        record_paper_trade_decision(
            item,
            "maybe",
            expected_proposal_fingerprint=item.proposal_fingerprint,
            decided_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
        )


def test_naive_decision_timestamp_is_rejected():
    item = create_paper_trade_approval_request(proposal(), asset="NIFTY")
    with pytest.raises(ValueError, match="timezone-aware"):
        record_paper_trade_decision(
            item,
            "YES",
            expected_proposal_fingerprint=item.proposal_fingerprint,
            decided_at=datetime(2026, 12, 26, 12, 0),
        )


def test_unapproved_or_blocked_allocation_cannot_request_approval():
    item = proposal()
    item.allocation.allowed = False
    with pytest.raises(ValueError, match="risk gate"):
        create_paper_trade_approval_request(item, asset="NIFTY")


def test_approval_is_blocked_without_independent_guardian_clearance():
    item = proposal()
    item.risk_guardian_passed = False
    with pytest.raises(ValueError, match="Risk Guardian"):
        create_paper_trade_approval_request(item, asset="NIFTY")
