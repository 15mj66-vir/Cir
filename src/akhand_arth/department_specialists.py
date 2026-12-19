"""Department-specific adapters from typed research inputs to advisory findings.

These adapters make the existing deterministic domains dispatchable by the
department worker. They do not fetch data, approve trades, or execute orders.
"""
from __future__ import annotations

from .contracts import AgentFinding, AgentTask, Stance
from .fundamental_analysis_domain import FundamentalAnalysisRequest, assess_fundamentals
from .market_intelligence_domain import MarketIntelligenceRequest, assess_market
from .orchestration import AgentRunner
from .quant_research_domain import QuantResearchRequest, assess_quant_research
from .technical_analysis_domain import TechnicalAnalysisRequest, assess_technical


def market_intelligence_runner(task: AgentTask) -> AgentFinding:
    request = MarketIntelligenceRequest.model_validate(
        task.context["market_intelligence"]
    )
    result = assess_market(request, now=task.created_at)
    return AgentFinding(
        agent_id="market-intelligence",
        summary=f"{result.regime}; stance={result.stance}",
        stance=result.stance,
        confidence=result.confidence,
        evidence=result.evidence,
        assumptions=[
            "The supplied completed bars, breadth and sector snapshot are accurate.",
            "This is market context, not a forecast or execution instruction.",
        ],
        veto=bool(result.warnings and result.stance is Stance.ABSTAIN),
    )


def technical_analysis_runner(task: AgentTask) -> AgentFinding:
    request = TechnicalAnalysisRequest.model_validate(
        task.context["technical_analysis"]
    )
    result = assess_technical(request, now=task.created_at)
    confidence = (
        result.efficiency_ratio20
        if result.stance in {Stance.BULLISH, Stance.BEARISH}
        else 1.0 - result.efficiency_ratio20
        if result.stance is Stance.NEUTRAL
        else 0.0
    )
    return AgentFinding(
        agent_id="technical-analysis",
        summary=f"{result.setup_label}; regime={result.regime}",
        stance=result.stance,
        confidence=max(0.0, min(1.0, confidence)),
        evidence=[
            f"SMA20={result.sma20:.4f}; SMA50={result.sma50:.4f}",
            f"ATR14={result.atr14:.4f}; efficiency={result.efficiency_ratio20:.3f}",
            f"volume ratio={result.volume_ratio:.3f}; confirmed={result.volume_confirmed}",
            *result.warnings,
        ],
        assumptions=[
            "The supplied completed OHLCV bars are accurate and correctly adjusted.",
            "Breakout confirmation is descriptive and does not predict continuation.",
        ],
        veto=result.stance is Stance.ABSTAIN,
    )


def fundamental_analysis_runner(task: AgentTask) -> AgentFinding:
    request = FundamentalAnalysisRequest.model_validate(
        task.context["fundamental_analysis"]
    )
    result = assess_fundamentals(request)
    return AgentFinding(
        agent_id="fundamental-analysis",
        summary=(
            f"financial quality checklist={result.quality_score:.1f}/100 "
            f"({result.quality_label})"
        ),
        stance=Stance.NEUTRAL,
        confidence=1.0,
        evidence=[
            f"revenue growth={result.revenue_growth_pct}",
            f"operating margin={result.operating_margin_pct}",
            f"ROE={result.return_on_equity_pct}; debt/equity={result.debt_to_equity}",
            f"free cash flow={result.free_cash_flow:g} {result.currency}",
            *result.warnings,
        ],
        assumptions=[
            "Caller-supplied statements are complete, comparable and correctly normalized.",
            "The quality checklist is not a valuation or a buy/sell signal.",
            *result.limitations,
        ],
    )


def quantitative_research_runner(task: AgentTask) -> AgentFinding:
    request = QuantResearchRequest.model_validate(
        task.context["quantitative_research"]
    )
    result = assess_quant_research(request)
    return AgentFinding(
        agent_id="quantitative-research",
        summary=(
            f"historical return={result.cumulative_return_pct:.2f}%; "
            f"annualized volatility={result.annualized_volatility_pct:.2f}%"
        ),
        stance=Stance.NEUTRAL,
        confidence=1.0,
        evidence=[
            f"Sharpe={result.sharpe_ratio}; Sortino={result.sortino_ratio}",
            f"maximum drawdown={result.maximum_drawdown_pct:.2f}%",
            f"benchmark beta={result.benchmark_beta}; alpha={result.annualized_alpha_pct}",
            *result.warnings,
        ],
        assumptions=[
            "Supplied price observations are aligned and adjusted consistently.",
            "Historical performance statistics do not predict future returns.",
            *result.methodology,
        ],
    )


def research_department_runners() -> dict[str, AgentRunner]:
    """Return concrete single-specialist runners for the four implemented domains."""
    return {
        "market-intelligence": market_intelligence_runner,
        "technical-analysis": technical_analysis_runner,
        "fundamental-analysis": fundamental_analysis_runner,
        "quantitative-research": quantitative_research_runner,
    }
