"""Fail-closed validation of a strategy signal before a paper proposal exists.

A strategy signal is only a candidate. It becomes eligible for proposal creation
only when its exact stop/side/lot risk request matches the upstream market gate.
This module never approves or submits an order.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from math import isclose, isfinite

from .contracts import RiskDecision, RiskRequest, Side, TradeProposal
from .indicators import Regime
from .market_pipeline import MarketPipelineResult
from .risk import evaluate_risk
from .strategies import Signal, Strategy


@dataclass(frozen=True)
class SignalValidationResult:
    accepted: bool
    strategy_name: str
    strategy_version: str
    side: Side | None
    entry_price: float | None
    stop_price: float | None
    risk: RiskDecision | None
    reasons: tuple[str, ...]


def validate_signal_candidate(
    market: MarketPipelineResult,
    strategy: Strategy,
    signal: Signal | None,
    *,
    entry_price: float,
    lot_size: float,
    risk_request: RiskRequest,
) -> SignalValidationResult:
    """Validate a signal against eligible market context and its exact risk request."""

    def reject(*reasons: str) -> SignalValidationResult:
        return SignalValidationResult(
            False, strategy.name, strategy.version, None, None, None, None, tuple(reasons)
        )

    if signal is None:
        return reject("strategy produced no signal")
    if not market.data_eligible:
        return reject("market data is not eligible")
    if market.flow is None or market.regime is Regime.UNKNOWN:
        return reject("market microstructure or regime evidence is unavailable")
    if not market.risk_ready or market.risk is None:
        return reject("upstream risk gate is not ready")
    if not isfinite(entry_price) or entry_price <= 0:
        return reject("entry price must be finite and positive")
    if not isfinite(lot_size) or lot_size <= 0:
        return reject("lot size must be finite and positive")
    if not isfinite(signal.stop_distance) or signal.stop_distance <= 0:
        return reject("signal stop distance must be finite and positive")

    stop_price = (
        entry_price - signal.stop_distance
        if signal.side is Side.BUY
        else entry_price + signal.stop_distance
    )
    if stop_price <= 0:
        return reject("signal stop price must be positive")

    matches = (
        risk_request.side is signal.side
        and isclose(risk_request.entry_price, entry_price, rel_tol=1e-9, abs_tol=1e-9)
        and isclose(risk_request.stop_price, stop_price, rel_tol=1e-9, abs_tol=1e-9)
        and isclose(risk_request.quantity_multiplier, lot_size, rel_tol=1e-9, abs_tol=1e-9)
    )
    if not matches:
        return reject("risk request does not match signal side, entry, stop and lot size")

    recalculated = evaluate_risk(risk_request)
    if recalculated != market.risk:
        return reject("upstream risk result does not match the signal-specific risk request")
    if not recalculated.allowed:
        return reject(*recalculated.reasons or ("risk engine denied the signal",))

    return SignalValidationResult(
        True,
        strategy.name,
        strategy.version,
        signal.side,
        entry_price,
        stop_price,
        recalculated,
        (),
    )


def create_paper_proposal(
    validated: SignalValidationResult,
    *,
    proposal_id: str,
    instrument: str,
    lot_size: float,
    expires_at: datetime,
) -> TradeProposal:
    """Build a hashable paper-only proposal; human approval remains a separate gate."""
    if not validated.accepted or validated.risk is None or not validated.risk.allowed:
        raise ValueError("only a fully validated, risk-approved signal can become a paper proposal")
    if not proposal_id.strip() or not instrument.strip():
        raise ValueError("proposal id and instrument are required")
    if validated.side is None or validated.entry_price is None or validated.stop_price is None:
        raise ValueError("validated signal is missing its trade parameters")
    if validated.risk.quantity < 1 or validated.risk.units <= 0:
        raise ValueError("validated risk result has no executable paper quantity")
    if not isclose(
        validated.risk.units,
        validated.risk.quantity * lot_size,
        rel_tol=1e-9,
        abs_tol=1e-9,
    ):
        raise ValueError("proposal lot size differs from the risk-approved lot size")
    if not validated.strategy_name.strip() or not validated.strategy_version.strip():
        raise ValueError("strategy name and version are required")

    return TradeProposal(
        proposal_id=proposal_id,
        instrument=instrument,
        side=validated.side,
        entry_price=validated.entry_price,
        stop_price=validated.stop_price,
        lots=validated.risk.quantity,
        lot_size=lot_size,
        estimated_loss=validated.risk.estimated_loss,
        strategy=validated.strategy_name,
        strategy_version=validated.strategy_version,
        expires_at=expires_at,
        execution_mode="paper",
    )
