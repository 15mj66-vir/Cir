"""Explicit YES/NO approval records for paper-trade proposals.

This module records authorization only. It has no broker or order-placement
integration and cannot execute a trade.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

from .portfolio_allocation_gate import GatedCapitalAllocation


class ApprovalDecision(StrEnum):
    YES = "YES"
    NO = "NO"


@dataclass(frozen=True)
class PaperTradeApprovalRequest:
    proposal_fingerprint: str
    asset: str
    allocation_amount: float
    planned_risk_amount: float
    request_id: str


@dataclass(frozen=True)
class PaperTradeApprovalReceipt:
    request_id: str
    proposal_fingerprint: str
    asset: str
    decision: ApprovalDecision
    authorized: bool
    decided_at_utc: str
    reason: str
    allocation_amount: float
    planned_risk_amount: float
    execution_mode: str = "paper_only"
    executed: bool = False


def create_paper_trade_approval_request(
    proposal: GatedCapitalAllocation,
    *,
    asset: str,
) -> PaperTradeApprovalRequest:
    """Create a content-bound approval request for one proposed asset allocation."""
    if proposal.execution_mode != "paper_only" or not proposal.approval_required:
        raise ValueError("proposal is not eligible for explicit paper approval")
    if not proposal.readiness_passed or not proposal.analytics_converged:
        raise ValueError("proposal data and analytics gates have not passed")
    if not proposal.allocation.allowed:
        raise ValueError("allocation risk gate has not passed")
    if not getattr(proposal, "risk_guardian_passed", False):
        raise ValueError("independent Risk Guardian gate has not passed")
    if asset not in proposal.allocation.allocations:
        raise ValueError("asset has no positive proposed allocation")

    item = proposal.allocation.allocations[asset]
    payload = {
        "asset": asset,
        "allocation_amount": item.allocation_amount,
        "planned_risk_amount": item.planned_risk_amount,
        "reconciliation_report_ids": dict(
            sorted(proposal.reconciliation_report_ids.items())
        ),
        "dataset_batch_ids": {
            key: list(value)
            for key, value in sorted(proposal.dataset_batch_ids.items())
        },
        "capital": proposal.allocation.capital,
        "risk_guardian_passed": proposal.risk_guardian_passed,
        "risk_guardian_vetoes": list(
            proposal.risk_guardian_report.vetoes
            if proposal.risk_guardian_report is not None else ()
        ),
        "risk_guardian_scaling_factors": dict(sorted(
            proposal.risk_guardian_report.scaling_factors.items()
            if proposal.risk_guardian_report is not None else ()
        )),
    }
    fingerprint = hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    request_id = hashlib.sha256(
        f"{fingerprint}|{asset}".encode("utf-8")
    ).hexdigest()
    return PaperTradeApprovalRequest(
        proposal_fingerprint=fingerprint,
        asset=asset,
        allocation_amount=item.allocation_amount,
        planned_risk_amount=item.planned_risk_amount,
        request_id=request_id,
    )


def record_paper_trade_decision(
    request: PaperTradeApprovalRequest,
    decision: ApprovalDecision | str,
    *,
    expected_proposal_fingerprint: str,
    decided_at: datetime,
) -> PaperTradeApprovalReceipt:
    """Record YES/NO against the exact displayed proposal; never execute orders."""
    if not isinstance(request, PaperTradeApprovalRequest):
        raise TypeError("a valid paper-trade approval request is required")
    try:
        normalized = ApprovalDecision(decision)
    except ValueError as exc:
        raise ValueError("decision must be exactly YES or NO") from exc
    if request.proposal_fingerprint != expected_proposal_fingerprint:
        raise ValueError(
            "proposal changed after approval request; create a new request"
        )
    if (
        not request.request_id
        or not request.proposal_fingerprint
        or not request.asset.strip()
    ):
        raise ValueError("approval request identity is incomplete")
    if (
        not math.isfinite(request.allocation_amount)
        or request.allocation_amount <= 0
        or not math.isfinite(request.planned_risk_amount)
        or request.planned_risk_amount < 0
    ):
        raise ValueError("approval request amounts are invalid")
    if decided_at.tzinfo is None or decided_at.utcoffset() is None:
        raise ValueError("decision timestamp must be timezone-aware")

    authorized = normalized is ApprovalDecision.YES
    return PaperTradeApprovalReceipt(
        request_id=request.request_id,
        proposal_fingerprint=request.proposal_fingerprint,
        asset=request.asset,
        decision=normalized,
        authorized=authorized,
        decided_at_utc=decided_at.astimezone(UTC).isoformat(),
        reason=(
            "user explicitly approved paper-trade proposal"
            if authorized
            else "user declined paper-trade proposal"
        ),
        allocation_amount=request.allocation_amount,
        planned_risk_amount=request.planned_risk_amount,
    )
