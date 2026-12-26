"""Explicitly approved paper exits posted to FIFO accounting.

No broker, live market data, automatic fills, or position mutation outside the
paper accounting ledger is used. The caller supplies the exit price and costs.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import asdict, dataclass
from datetime import UTC, datetime

from .paper_accounting import PaperAccountingLedger
from .paper_kill_switch import PaperExitProposal


@dataclass(frozen=True)
class PaperExitApproval:
    proposal_id: str
    decision: str
    authorized: bool
    execution_mode: str = "paper_only"
    executed: bool = False
    approval_id: str = ""


@dataclass(frozen=True)
class PaperExitSimulation:
    exit_event_id: str
    proposal_id: str
    position_id: str
    asset: str
    quantity: int
    reference_price: float
    simulated_price: float
    brokerage: float
    other_costs: float
    realized_pnl: float
    approved: bool
    posted_to_accounting: bool
    execution_mode: str = "paper_only"
    live_order_submitted: bool = False


def simulate_approved_paper_exit(
    proposal: PaperExitProposal,
    approval: PaperExitApproval,
    *,
    exit_price: float,
    brokerage: float,
    other_costs: float,
    occurred_at: datetime,
    accounting: PaperAccountingLedger,
    audit_trail=None,
) -> PaperExitSimulation:
    """Post an explicitly approved exit at caller-supplied simulation inputs."""
    if not isinstance(proposal, PaperExitProposal):
        raise TypeError("a valid paper exit proposal is required")
    if not isinstance(approval, PaperExitApproval):
        raise TypeError("a valid paper exit approval is required")
    if (
        approval.decision != "YES"
        or not approval.authorized
        or approval.executed
        or approval.execution_mode != "paper_only"
    ):
        raise ValueError("an unused, authorized YES paper exit approval is required")
    if proposal.execution_mode != "paper_only":
        raise ValueError("only paper exit proposals can be simulated")
    if proposal.action_status != "PROPOSED_NOT_EXECUTED":
        raise ValueError("exit proposal is not in a reviewable state")
    if not approval.proposal_id.strip():
        raise ValueError("approval proposal ID cannot be blank")
    if not approval.approval_id.strip():
        raise ValueError("unique exit approval ID is required")
    if approval.proposal_id != proposal.position_id:
        raise ValueError("exit approval does not match the proposed position")
    if any(
        not math.isfinite(value) or value < 0
        for value in (exit_price, brokerage, other_costs)
    ) or exit_price <= 0:
        raise ValueError("exit price and costs must be finite and valid")
    if occurred_at.tzinfo is None or occurred_at.utcoffset() is None:
        raise ValueError("exit timestamp must be timezone-aware")
    snapshot = accounting.snapshot()
    if snapshot.positions.get(proposal.asset, 0) < proposal.quantity:
        raise ValueError("proposed exit quantity exceeds the open paper position")
    event_identity = (
        f"{proposal.position_id}|{proposal.asset}|{proposal.quantity}|"
        f"{exit_price:.12g}|{brokerage:.12g}|{other_costs:.12g}|"
        f"{occurred_at.astimezone(UTC).isoformat()}"
    )
    event_id = "paper-exit-" + hashlib.sha256(
        event_identity.encode("utf-8")
    ).hexdigest()
    if audit_trail is not None:
        audit_trail.append(
            f"paper-exit-intent:{event_id}",
            "PAPER_EXIT_APPROVED_INTENT",
            {
                "proposal": asdict(proposal),
                "approval": asdict(approval),
                "exit_price": exit_price,
                "brokerage": brokerage,
                "other_costs": other_costs,
            },
        )
    realized = accounting.record_sell(
        event_id=event_id,
        asset=proposal.asset,
        quantity=proposal.quantity,
        price=exit_price,
        brokerage=brokerage,
        other_costs=other_costs,
        occurred_at=occurred_at,
        approval_id=approval.approval_id,
    )
    result = PaperExitSimulation(
        exit_event_id=event_id,
        proposal_id=approval.proposal_id,
        position_id=proposal.position_id,
        asset=proposal.asset,
        quantity=proposal.quantity,
        reference_price=proposal.proposed_reference_price,
        simulated_price=exit_price,
        brokerage=brokerage,
        other_costs=other_costs,
        realized_pnl=realized,
        approved=True,
        posted_to_accounting=True,
    )
    if audit_trail is not None:
        audit_trail.append(
            f"paper-exit:{event_id}",
            "PAPER_EXIT_SIMULATED",
            asdict(result),
        )
    return result
