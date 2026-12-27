"""Paper hedge desk: watch, propose, wait for YES/NO, fill from the real book, reconcile."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta

from ..audit import AuditLog
from ..contracts import ApprovalDecision, Side
from ..market_data import DepthSnapshot
from .fills import Fill, simulate_fill
from .greeks import Position, portfolio_exposure
from .guardian import Guardian, Verdict
from .hedge import Choice, HedgePolicy, rank_hedges


@dataclass(frozen=True)
class HedgeProposal:
    proposal_id: str
    choice: Choice
    verdict: Verdict
    delta_before: float
    expires_at: datetime


@dataclass
class PaperDesk:
    guardian: Guardian
    policy: HedgePolicy
    rate: float
    beta: Mapping[str, float] = field(default_factory=dict)
    lots: Mapping[str, float] = field(default_factory=dict)
    book: list[Position] = field(default_factory=list)
    audit: AuditLog = field(default_factory=AuditLog)
    lifetime: timedelta = timedelta(minutes=2)
    _pending: dict[str, HedgeProposal] = field(default_factory=dict)
    _count: int = 0

    def propose(
        self,
        now: datetime,
        last_quote: datetime | None,
        pnl_today: float,
        candidates: Mapping[str, tuple[Sequence[Position], float]],
        sessions_since: int | None = None,
        spread: float = 0.0,
        margin_after: float = 0.0,
    ) -> HedgeProposal | None:
        """None means nothing to do, or nothing the guardian accepts. Reasons go to the audit."""
        self.guardian.observe(now, last_quote, pnl_today)
        delta = portfolio_exposure(self.book, self.rate, self.beta).delta
        if not self.policy.due(delta, sessions_since):
            return None
        for choice in rank_hedges(self.book, candidates, self.rate, self.policy.outer, self.beta):
            if not choice.orders:
                continue
            verdict = self.guardian.review(
                self.book, [*self.book, *choice.orders], self.rate, margin_after, spread,
                self.beta, choice.cost,
            )
            if not verdict.allowed:
                self.audit.record("hedge_denied", choice.name, reasons=list(verdict.reasons))
                continue
            self._count += 1
            made = HedgeProposal(
                f"H{self._count}", choice, verdict, delta, now + self.lifetime
            )
            self._pending[made.proposal_id] = made
            self.audit.record("hedge_proposed", made.proposal_id, option=choice.name)
            return made
        return None

    def decide(
        self,
        proposal_id: str,
        decision: ApprovalDecision,
        approver: str,
        now: datetime,
        books: Sequence[DepthSnapshot],
    ) -> list[Fill]:
        """One use only. Fills come from fresh order books, one per leg, never from the LTP."""
        made = self._pending.pop(proposal_id, None)
        if made is None:
            raise KeyError("unknown or already used proposal")
        if decision is not ApprovalDecision.YES:
            self.audit.record("hedge_rejected", proposal_id, approver)
            return []
        if now > made.expires_at:
            self.audit.record("hedge_expired", proposal_id, approver)
            return []
        if len(books) != len(made.choice.orders):
            raise ValueError("one order book per leg is required")
        fills = []
        for order, depth in zip(made.choice.orders, books, strict=True):
            side = Side.BUY if order.units > 0 else Side.SELL
            fill = simulate_fill(
                depth, side, abs(order.units), self.lots.get(order.underlying, 1.0), now
            )
            fills.append(fill)
            if fill.units:
                sign = 1 if order.units > 0 else -1
                self.book.append(replace(order, units=sign * fill.units, price=fill.average))
            self.audit.record(
                "hedge_fill", proposal_id, approver, status=fill.status, units=fill.units,
                price=fill.average, reason=fill.reason,
            )
        return fills

    def reconcile(self, external: Mapping[tuple, float]) -> list[tuple]:
        """Signed units per contract. Any difference is returned and audited."""
        ours: dict[tuple, float] = {}
        for p in self.book:
            key = (p.underlying, p.kind, p.strike)
            ours[key] = ours.get(key, 0.0) + p.units
        wrong = sorted(k for k in ours.keys() | external.keys()
                       if abs(ours.get(k, 0.0) - external.get(k, 0.0)) > 1e-9)
        self.audit.record("hedge_reconciled", "book", mismatches=[str(k) for k in wrong])
        return wrong
