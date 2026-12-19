"""Human approval gate for paper-only trade proposals.

This module records an explicit Yes/No decision. It does not place orders and
cannot authorize live broker execution.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from threading import Lock

from .audit import AuditLog
from .contracts import (
    ApprovalDecision,
    ApprovalRecord,
    RiskDecision,
    TradeProposal,
)


class ApprovalGateError(ValueError):
    """A proposal cannot be approved or replayed under the current controls."""


class PaperApprovalGate:
    """Single-use, hash-bound approval ledger for paper proposals only."""

    def __init__(
        self,
        clock: Callable[[], datetime] | None = None,
        audit_log: AuditLog | None = None,
    ) -> None:
        self._clock = clock or (lambda: datetime.now(UTC))
        self._audit_log = audit_log
        self._lock = Lock()
        self._decisions: dict[str, ApprovalRecord] = {}

    def decide(
        self,
        proposal: TradeProposal,
        decision: ApprovalDecision,
        *,
        approver: str,
        risk: RiskDecision,
    ) -> ApprovalRecord:
        now = self._clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ApprovalGateError("approval clock must return an aware timestamp")
        if proposal.execution_mode != "paper":
            raise ApprovalGateError("only paper execution proposals are accepted")
        if now >= proposal.expires_at:
            raise ApprovalGateError("proposal has expired")
        if not approver.strip():
            raise ApprovalGateError("approver identity is required")
        if decision is ApprovalDecision.YES:
            if not risk.allowed:
                raise ApprovalGateError("risk engine denied this proposal")
            if proposal.lots != risk.quantity:
                raise ApprovalGateError("proposal lots do not match risk-approved quantity")
            if proposal.estimated_loss > risk.max_planned_loss:
                raise ApprovalGateError("proposal loss exceeds the planned-risk ceiling")
            if proposal.estimated_loss > risk.estimated_loss + 1e-9:
                raise ApprovalGateError("proposal loss exceeds the risk estimate")

        with self._lock:
            if proposal.proposal_id in self._decisions:
                raise ApprovalGateError("proposal already has a final decision")
            record = ApprovalRecord(
                proposal_id=proposal.proposal_id,
                proposal_hash=proposal.digest,
                decision=decision,
                approver=approver.strip(),
                approved_at=now,
            )
            if self._audit_log is not None:
                self._audit_log.record(
                    action="paper_approval_decided",
                    entity=proposal.proposal_id,
                    actor=approver.strip(),
                    proposal_hash=proposal.digest,
                    decision=decision.value,
                    instrument=proposal.instrument,
                    side=proposal.side.value,
                    lots=proposal.lots,
                    estimated_loss=proposal.estimated_loss,
                    max_planned_loss=risk.max_planned_loss,
                )
            self._decisions[proposal.proposal_id] = record
            return record

    def is_approved_for_paper(
        self, proposal: TradeProposal, record: ApprovalRecord
    ) -> bool:
        """Check exact proposal identity and the recorded affirmative decision."""
        with self._lock:
            stored = self._decisions.get(proposal.proposal_id)
            return bool(
                stored is not None
                and stored == record
                and record.decision is ApprovalDecision.YES
                and record.proposal_hash == proposal.digest
                and proposal.execution_mode == "paper"
                and self._clock() < proposal.expires_at
            )

    def get_decision(self, proposal_id: str) -> ApprovalRecord | None:
        with self._lock:
            return self._decisions.get(proposal_id)
