"""Deterministic paper-only fill simulation with a pre-fill risk recheck.

This module has no broker connection and does not place real orders. The
append-only ledger object is in-memory; durable persistence is a separate task.
"""
from __future__ import annotations

import hashlib
import math
from dataclasses import dataclass
from datetime import UTC, datetime

from .paper_trade_approval import ApprovalDecision, PaperTradeApprovalReceipt
from .portfolio_risk import (
    PortfolioPosition,
    PortfolioRiskLimits,
    PortfolioRiskReport,
    evaluate_portfolio_risk,
)


@dataclass(frozen=True)
class PaperSimulatedFill:
    fill_id: str
    approval_request_id: str
    proposal_fingerprint: str
    asset: str
    quantity: int
    reference_price: float
    fill_price: float
    notional: float
    slippage_cost: float
    brokerage: float
    other_costs: float
    total_costs: float
    planned_risk_including_costs: float
    filled_at_utc: str
    execution_mode: str = "paper_only"
    live_order_submitted: bool = False


@dataclass(frozen=True)
class PaperPositionLedger:
    """Immutable in-memory ledger snapshot; append returns a new snapshot."""

    fills: tuple[PaperSimulatedFill, ...] = ()

    def append(self, fill: PaperSimulatedFill) -> PaperPositionLedger:
        if any(item.fill_id == fill.fill_id for item in self.fills):
            raise ValueError("duplicate paper fill ID")
        if any(
            item.approval_request_id == fill.approval_request_id
            for item in self.fills
        ):
            raise ValueError("approval request has already been recorded in ledger")
        return PaperPositionLedger(self.fills + (fill,))


@dataclass(frozen=True)
class PaperFillResult:
    fill: PaperSimulatedFill
    risk_report: PortfolioRiskReport


def simulate_approved_paper_fill(
    receipt: PaperTradeApprovalReceipt,
    *,
    reference_price: float,
    lot_size: int,
    slippage_bps: float,
    brokerage: float,
    other_costs: float,
    existing_positions: tuple[PortfolioPosition, ...],
    risk_limits: PortfolioRiskLimits,
    current_equity: float,
    peak_equity: float,
    filled_at: datetime,
) -> PaperFillResult:
    """Simulate a buy fill only after YES and a fresh portfolio risk check."""
    if not isinstance(receipt, PaperTradeApprovalReceipt):
        raise TypeError("a valid paper approval receipt is required")
    if (
        receipt.decision is not ApprovalDecision.YES
        or not receipt.authorized
        or receipt.execution_mode != "paper_only"
        or receipt.executed
    ):
        raise ValueError("a valid, unused YES paper approval is required")
    if (
        not receipt.request_id
        or not receipt.proposal_fingerprint
        or not receipt.asset.strip()
    ):
        raise ValueError("approval receipt identity is incomplete")
    if (
        not math.isfinite(reference_price)
        or reference_price <= 0
        or not math.isfinite(slippage_bps)
        or not 0 <= slippage_bps < 10_000
        or not math.isfinite(brokerage)
        or brokerage < 0
        or not math.isfinite(other_costs)
        or other_costs < 0
    ):
        raise ValueError("fill price, slippage and costs are invalid")
    if isinstance(lot_size, bool) or not isinstance(lot_size, int) or lot_size <= 0:
        raise ValueError("lot size must be a positive integer")
    if filled_at.tzinfo is None or filled_at.utcoffset() is None:
        raise ValueError("fill timestamp must be timezone-aware")
    if (
        not math.isfinite(receipt.allocation_amount)
        or receipt.allocation_amount <= 0
        or not math.isfinite(receipt.planned_risk_amount)
        or receipt.planned_risk_amount < 0
    ):
        raise ValueError("approved allocation amounts are invalid")

    fill_price = reference_price * (1.0 + slippage_bps / 10_000.0)
    quantity = int(receipt.allocation_amount // (fill_price * lot_size)) * lot_size
    if quantity <= 0:
        raise ValueError("approved allocation cannot fund one complete lot")
    notional = quantity * fill_price
    slippage_cost = quantity * (fill_price - reference_price)
    total_costs = slippage_cost + brokerage + other_costs
    risk_including_costs = receipt.planned_risk_amount + total_costs
    proposed_position = PortfolioPosition(
        receipt.asset,
        notional,
        risk_including_costs,
    )
    risk_report = evaluate_portfolio_risk(
        existing_positions + (proposed_position,),
        risk_limits,
        current_equity=current_equity,
        peak_equity=peak_equity,
    )
    if not risk_report.allowed:
        raise ValueError(
            "pre-fill portfolio risk recheck blocked simulated fill: "
            + "; ".join(risk_report.violations)
        )

    filled_at_utc = filled_at.astimezone(UTC).isoformat()
    identity = (
        f"{receipt.request_id}|{receipt.proposal_fingerprint}|{quantity}|"
        f"{fill_price:.12g}|{filled_at_utc}"
    )
    fill_id = hashlib.sha256(identity.encode("utf-8")).hexdigest()
    fill = PaperSimulatedFill(
        fill_id=fill_id,
        approval_request_id=receipt.request_id,
        proposal_fingerprint=receipt.proposal_fingerprint,
        asset=receipt.asset,
        quantity=quantity,
        reference_price=reference_price,
        fill_price=fill_price,
        notional=notional,
        slippage_cost=slippage_cost,
        brokerage=brokerage,
        other_costs=other_costs,
        total_costs=total_costs,
        planned_risk_including_costs=risk_including_costs,
        filled_at_utc=filled_at_utc,
    )
    return PaperFillResult(fill=fill, risk_report=risk_report)
