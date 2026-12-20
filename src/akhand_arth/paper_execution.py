"""Human-approved, fail-closed paper execution simulator.

No broker connectivity, live order routing, or claim of executable fills exists
in this module. State is process-local and suitable only for tests/paper demos.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from .options_risk import RiskBudget
from .contracts import (
    ApprovalDecision,
    ApprovalRecord,
    TradeProposal,
)


class KillSwitchState(StrEnum):
    ARMED = "armed"
    TRIPPED = "tripped"


class PaperExecutionError(RuntimeError):
    """Raised when a proposal fails a paper execution safety gate."""


@dataclass(frozen=True)
class PaperFill:
    proposal_id: str
    proposal_hash: str
    instrument: str
    side: str
    lots: int
    lot_size: float
    assumed_price: float
    assumed_at: datetime
    execution_mode: str = "paper"
    simulated: bool = True


@dataclass
class PaperExecutionEngine:
    """In-memory approval ledger and kill-switch-gated paper simulator."""

    kill_switch: KillSwitchState = KillSwitchState.ARMED
    fills: list[PaperFill] = field(default_factory=list)
    consumed_proposals: set[str] = field(default_factory=set)

    def trip_kill_switch(self) -> None:
        self.kill_switch = KillSwitchState.TRIPPED

    def reset_kill_switch(self, *, operator_confirmed: bool) -> None:
        if not operator_confirmed:
            raise PaperExecutionError("explicit operator confirmation required")
        self.kill_switch = KillSwitchState.ARMED

    def submit(
        self,
        proposal: TradeProposal,
        approval: ApprovalRecord,
        now: datetime,
        risk_budget: RiskBudget,
    ) -> PaperFill:
        """Accept a matching, unexpired YES approval once, in paper mode only."""
        if now.tzinfo is None or proposal.expires_at.tzinfo is None:
            raise PaperExecutionError("timezone-aware timestamps are required")
        if self.kill_switch is KillSwitchState.TRIPPED:
            raise PaperExecutionError("kill switch is tripped")
        if proposal.execution_mode != "paper":
            raise PaperExecutionError("only paper execution is permitted")
        if now >= proposal.expires_at:
            raise PaperExecutionError("proposal has expired")
        if proposal.estimated_loss <= 0:
            raise PaperExecutionError("estimated_loss must be positive")
        if proposal.estimated_loss > risk_budget.amount:
            raise PaperExecutionError(
                "proposal estimated_loss exceeds the per-trade risk budget"
            )
        if approval.decision is not ApprovalDecision.YES:
            raise PaperExecutionError("explicit YES approval is required")
        if approval.proposal_id != proposal.proposal_id:
            raise PaperExecutionError("approval proposal_id mismatch")
        if approval.proposal_hash != proposal.digest:
            raise PaperExecutionError("approval hash mismatch; proposal changed")
        if approval.approved_at.tzinfo is None or approval.approved_at > now:
            raise PaperExecutionError("approval timestamp is invalid")
        if approval.approved_at >= proposal.expires_at:
            raise PaperExecutionError("approval was recorded after proposal expiry")
        if proposal.proposal_id in self.consumed_proposals:
            raise PaperExecutionError("proposal has already been consumed")

        fill = PaperFill(
            proposal_id=proposal.proposal_id,
            proposal_hash=proposal.digest,
            instrument=proposal.instrument,
            side=proposal.side.value,
            lots=proposal.lots,
            lot_size=proposal.lot_size,
            assumed_price=proposal.entry_price,
            assumed_at=now,
        )
        self.fills.append(fill)
        self.consumed_proposals.add(proposal.proposal_id)
        return fill
