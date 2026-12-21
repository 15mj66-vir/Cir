"""Deterministic first-pass research handlers for the department worker runtime.

These handlers analyse only caller-supplied market bars. They do not fetch live
prices, estimate calibrated probabilities, create orders, or authorize execution.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from math import isfinite
from typing import Any, Literal

from pydantic import Field

from .contracts import Contract, RiskRequest, Side
from .department_workers import TaskHandler
from .risk import evaluate_risk


class OHLCVBar(Contract):
    timestamp: datetime
    open: float = Field(gt=0)
    high: float = Field(gt=0)
    low: float = Field(gt=0)
    close: float = Field(gt=0)
    volume: float = Field(ge=0)

    def model_post_init(self, __context: Any) -> None:
        if self.timestamp.tzinfo is None or self.timestamp.utcoffset() is None:
            raise ValueError("bar timestamp must be timezone-aware")
        if self.high < max(self.open, self.close, self.low):
            raise ValueError("bar high is inconsistent with OHLC values")
        if self.low > min(self.open, self.close, self.high):
            raise ValueError("bar low is inconsistent with OHLC values")


class MarketIntelligenceInput(Contract):
    instrument: str = Field(min_length=1, max_length=64)
    timeframe: str = Field(min_length=1, max_length=16)
    source_ref: str = Field(min_length=1, max_length=512)
    bars: list[OHLCVBar] = Field(min_length=2, max_length=5000)


class MarketIntelligenceFinding(Contract):
    instrument: str
    timeframe: str
    stance: Literal["bullish", "bearish", "neutral", "abstain"]
    latest_close: float
    sma20: float | None
    return_pct: float | None
    volume_ratio: float | None
    data_age_seconds: float
    quality_ok: bool
    evidence_refs: list[str]
    limitations: list[str]


class QuantResearchFinding(Contract):
    instrument: str
    stance: Literal["bullish", "bearish", "neutral", "abstain"]
    scenario: Literal[
        "trend_continuation_watch", "downtrend_watch", "range_or_conflict", "insufficient_data"
    ]
    evidence_count: int
    research_score: float
    assumptions: list[str]
    evidence_refs: list[str]
    advisory_only: Literal[True] = True


class RiskGuardianFinding(Contract):
    instrument: str
    decision: Literal["veto", "review_required"]
    reasons: list[str]
    planned_risk_allowed: bool | None
    planned_risk: float | None
    risk_ceiling: float | None
    requires_human_yes_no: Literal[True] = True
    paper_only: Literal[True] = True


def _bars(payload: Mapping[str, Any]) -> MarketIntelligenceInput:
    return MarketIntelligenceInput.model_validate(payload)


def market_intelligence_handler(
    task_id: str,
    payload: Mapping[str, Any],
    *,
    clock: Any = lambda: datetime.now(UTC),
    max_data_age: timedelta = timedelta(minutes=15),
) -> dict[str, Any]:
    """Summarize supplied OHLCV bars with transparent, non-probabilistic rules."""
    del task_id  # The durable queue task ID remains the idempotency key at the caller.
    request = _bars(payload)
    bars = request.bars
    if any(left.timestamp >= right.timestamp for left, right in zip(bars, bars[1:], strict=False)):
        raise ValueError("bars must be strictly chronological")
    now = clock()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("clock must return a timezone-aware datetime")
    age = max(0.0, (now - bars[-1].timestamp).total_seconds())
    quality_ok = age <= max_data_age.total_seconds()
    limitations: list[str] = []
    if bars[-1].timestamp > now + timedelta(minutes=5):
        quality_ok = False
        limitations.append("latest supplied bar timestamp is unexpectedly in the future")
    if not quality_ok and not limitations:
        limitations.append("latest supplied bar is stale")
    sma20 = None
    return_pct = None
    volume_ratio = None
    stance: Literal["bullish", "bearish", "neutral", "abstain"] = "abstain"
    if len(bars) >= 20:
        sma20 = sum(bar.close for bar in bars[-20:]) / 20
        return_pct = (bars[-1].close / bars[-2].close - 1) * 100
        prior_volume = sum(bar.volume for bar in bars[-20:-1]) / 19
        volume_ratio = bars[-1].volume / prior_volume if prior_volume > 0 else None
        if quality_ok:
            if bars[-1].close > sma20 and return_pct > 0:
                stance = "bullish"
            elif bars[-1].close < sma20 and return_pct < 0:
                stance = "bearish"
            else:
                stance = "neutral"
    else:
        limitations.append("at least 20 bars are required for the SMA20 rule")
    return MarketIntelligenceFinding(
        instrument=request.instrument,
        timeframe=request.timeframe,
        stance=stance,
        latest_close=bars[-1].close,
        sma20=sma20,
        return_pct=return_pct,
        volume_ratio=volume_ratio,
        data_age_seconds=age,
        quality_ok=quality_ok,
        evidence_refs=[request.source_ref],
        limitations=limitations,
    ).model_dump(mode="json")


def quant_research_handler(
    task_id: str, payload: Mapping[str, Any]
) -> dict[str, Any]:
    """Translate one market finding into an auditable scenario, not a trade signal."""
    del task_id
    market = MarketIntelligenceFinding.model_validate(payload.get("market_finding"))
    assumptions = [
        "Only the supplied timeframe and source reference were analysed.",
        "The scenario label is a deterministic research classification, not a probability.",
        "No calibrated win rate, expected return, or execution edge is inferred.",
    ]
    if not market.quality_ok or market.stance == "abstain":
        scenario = "insufficient_data"
        score = 0.0
        stance = "abstain"
    elif market.stance == "bullish":
        scenario = "trend_continuation_watch"
        score = 1.0
        stance = "bullish"
    elif market.stance == "bearish":
        scenario = "downtrend_watch"
        score = -1.0
        stance = "bearish"
    else:
        scenario = "range_or_conflict"
        score = 0.0
        stance = "neutral"
    finding = QuantResearchFinding(
        instrument=market.instrument,
        stance=stance,
        scenario=scenario,
        evidence_count=len(market.evidence_refs),
        research_score=score,
        assumptions=assumptions,
        evidence_refs=market.evidence_refs,
    )
    return finding.model_dump(mode="json")


def risk_guardian_handler(
    task_id: str,
    payload: Mapping[str, Any],
    *,
    clock: Any = lambda: datetime.now(UTC),
    max_data_age: timedelta = timedelta(minutes=15),
) -> dict[str, Any]:
    """Apply hard evidence/risk gates; never grant execution permission."""
    del task_id
    market = MarketIntelligenceFinding.model_validate(payload.get("market_finding"))
    quant = QuantResearchFinding.model_validate(payload.get("quant_finding"))
    reasons: list[str] = []
    if not market.quality_ok:
        reasons.append("market data failed freshness validation")
    now = clock()
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("clock must return a timezone-aware datetime")
    effective_data_age = market.data_age_seconds
    artifact_created_at = payload.get("market_artifact_created_at")
    if artifact_created_at is not None:
        if isinstance(artifact_created_at, str):
            artifact_created_at = datetime.fromisoformat(
                artifact_created_at.replace("Z", "+00:00")
            )
        if (
            not isinstance(artifact_created_at, datetime)
            or artifact_created_at.tzinfo is None
            or artifact_created_at.utcoffset() is None
        ):
            reasons.append("market artifact creation timestamp is invalid")
        else:
            elapsed = (now - artifact_created_at).total_seconds()
            if elapsed < 0:
                reasons.append("market artifact creation timestamp is in the future")
            else:
                effective_data_age += elapsed
    if effective_data_age > max_data_age.total_seconds():
        reasons.append(
            f"market evidence is stale at Risk Guardian ({effective_data_age:.1f}s old)"
        )
    if market.stance == "abstain" or quant.stance == "abstain":
        reasons.append("research evidence is insufficient")
    if market.instrument != quant.instrument:
        reasons.append("market and quant instrument identifiers differ")
    if not market.evidence_refs or not set(market.evidence_refs).intersection(
        quant.evidence_refs
    ):
        reasons.append("quant finding lacks traceable market evidence")
    if not isfinite(quant.research_score):
        reasons.append("quant score is not finite")
    planned_risk_allowed = None
    planned_risk = None
    risk_ceiling = None
    risk_input = payload.get("risk_request")
    if risk_input is None:
        reasons.append("planned risk request is missing")
    else:
        request = RiskRequest.model_validate(risk_input)
        if request.side is None:
            reasons.append("planned trade direction is missing")
        elif market.stance == "bullish" and request.side is not Side.BUY:
            reasons.append("direction conflict: bullish market evidence cannot authorize SELL")
        elif market.stance == "bearish" and request.side is not Side.SELL:
            reasons.append("direction conflict: bearish market evidence cannot authorize BUY")
        elif market.stance not in {"bullish", "bearish"}:
            reasons.append("market evidence has no directional stance for a directional trade")
        if quant.stance != market.stance:
            reasons.append("market and quant directional stances conflict")
        if request.risk_fraction > 0.005:
            reasons.append("planned risk exceeds the 0.5% per-trade ceiling")
        risk = evaluate_risk(request)
        planned_risk_allowed = risk.allowed
        planned_risk = risk.estimated_loss
        risk_ceiling = risk.max_planned_loss
        if not risk.allowed:
            reasons.extend(risk.reasons)
    decision = "veto" if reasons else "review_required"
    return RiskGuardianFinding(
        instrument=market.instrument,
        decision=decision,
        reasons=reasons or [
            "deterministic research checks passed; this is not an execution authorization",
            "a human YES/NO decision and the paper broker's independent gates are still mandatory",
        ],
        planned_risk_allowed=planned_risk_allowed,
        planned_risk=planned_risk,
        risk_ceiling=risk_ceiling,
    ).model_dump(mode="json")


def research_handler_registry() -> dict[str, TaskHandler]:
    """Return the three deterministic handlers for DepartmentDispatcher."""
    return {
        "market-intelligence": market_intelligence_handler,
        "quant-research": quant_research_handler,
        "risk-guardian": risk_guardian_handler,
    }
