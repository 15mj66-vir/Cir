"""Three working specialists. Deterministic, so they are free, fast and repeatable.

Task context keys: `bars` (list of Bar), `flow` (FlowFeatures), `risk_request`
(RiskRequest), `data_problems` (list of str). JSON forms of these are accepted too.
"""
from __future__ import annotations

from pydantic import TypeAdapter

from .contracts import AgentFinding, AgentTask, RiskRequest, Stance
from .indicators import Regime, classify_regime, efficiency_ratio
from .market_data import Bar
from .microstructure import FlowFeatures
from .orchestration import AgentRunner
from .risk import evaluate_risk

_BARS = TypeAdapter(list[Bar])


def market_intelligence(task: AgentTask) -> AgentFinding:
    me = "market-intelligence"
    bars = _BARS.validate_python(task.context.get("bars") or [])
    regime = classify_regime(bars)
    if regime is Regime.UNKNOWN:
        return AgentFinding(agent_id=me, summary="not enough bars", confidence=0)
    er = efficiency_ratio([b.close for b in bars])
    stance = {Regime.UP: Stance.BULLISH, Regime.DOWN: Stance.BEARISH}.get(regime, Stance.NEUTRAL)
    return AgentFinding(
        agent_id=me,
        summary=f"regime is {regime}",
        stance=stance,
        confidence=er if stance is not Stance.NEUTRAL else 1 - er,
        evidence=[f"20-bar efficiency ratio {er:.2f}", f"last close {bars[-1].close}"],
        assumptions=["the recent regime persists"],
    )


def microstructure(task: AgentTask) -> AgentFinding:
    me = "microstructure"
    if not task.context.get("flow"):
        return AgentFinding(agent_id=me, summary="no order-book data", confidence=0)
    flow = FlowFeatures.model_validate(task.context["flow"])
    parts = (flow.depth_imbalance, flow.order_flow_imbalance, flow.delta_ratio)
    score = sum(parts) / 3
    stance = Stance.NEUTRAL
    if abs(score) >= 0.15:
        stance = Stance.BULLISH if score > 0 else Stance.BEARISH
    confidence = min(1.0, abs(score)) if stance is not Stance.NEUTRAL else 1 - abs(score)
    return AgentFinding(
        agent_id=me,
        summary=f"flow score {score:+.2f}",
        stance=stance,
        confidence=confidence * (1 - flow.unclassified_ratio),
        evidence=[
            f"depth {parts[0]:+.2f}, OFI {parts[1]:+.2f}, delta {parts[2]:+.2f}",
            f"spread {flow.spread_bps:.1f} bps",
            f"absorption proxy: {flow.absorption or 'none'}",
        ],
        assumptions=["visible depth is representative; hidden orders are not seen"],
    )


def risk_review(task: AgentTask) -> AgentFinding:
    """Votes on safety only, never on direction."""
    me, problems = "risk-review", list(task.context.get("data_problems") or [])
    evidence = []
    if not task.context.get("risk_request"):
        problems.append("no risk request supplied")
    else:
        decision = evaluate_risk(RiskRequest.model_validate(task.context["risk_request"]))
        problems += decision.reasons
        evidence.append(
            f"planned loss {decision.estimated_loss:.2f} of {decision.max_planned_loss:.2f} allowed"
        )
    stances = {f["stance"] for f in task.context.get("peer_findings", [])}
    if {"bullish", "bearish"} <= stances:
        problems.append("specialists disagree on direction")
    return AgentFinding(
        agent_id=me,
        summary="; ".join(problems) or "within planned-risk limits",
        veto=bool(problems),
        confidence=1.0,
        evidence=evidence,
        assumptions=["fills near the stop; a gap can lose more than planned"],
    )


def initial_cohort() -> dict[str, AgentRunner]:
    return {
        "market-intelligence": market_intelligence,
        "microstructure": microstructure,
        "risk-review": risk_review,
    }
