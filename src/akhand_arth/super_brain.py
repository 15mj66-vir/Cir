"""Central Super Brain: runs all 21 departments once, in order, and gives one decision.

    data -> research departments -> strategy -> backtest -> risk -> allocation -> proposal

The caller supplies every input; nothing is fetched. A department without its input says
`no_data` instead of guessing. The result is NO_TRADE or a PAPER proposal that still needs the
owner's approval. There is no broker call here.
"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import datetime, timedelta
from enum import StrEnum
from itertools import pairwise
from math import log
from typing import Any
from zoneinfo import ZoneInfo

from pydantic import AwareDatetime, Field, model_validator

from .allocation import AllocationLimits, AllocationRequest, OpenRisk, allocate
from .audit import AuditLog
from .backtest import BacktestConfig, run_backtest
from .bars import Bar
from .contracts import AgentFinding, Contract, RiskRequest, Side, Stance, TradeProposal, utc_now
from .costs import CostSchedule
from .cycles import assess_cycles
from .direction_model import assess_direction
from .fundamental_analysis_domain import FundamentalAnalysisRequest, assess_fundamentals
from .market_data import Venue
from .market_intelligence_domain import (
    MarketBreadth,
    MarketIntelligenceRequest,
    SectorRelativeStrength,
    assess_market,
)
from .microstructure import FlowFeatures
from .money_making.features import Series, compute
from .money_making.regimes import Trend, trend_at, volatility_at
from .news_events import NewsItem, ScheduledEvent, assess_news
from .options import OptionKind, black_scholes, implied_volatility
from .orchestration import build_consensus
from .probability import (
    drawdown_risk,
    edge_p_value,
    holm_adjust,
    mean_interval,
    touch_probability,
    win_rate_interval,
)
from .quant_research_domain import QuantResearchRequest, assess_quant_research
from .risk import evaluate_risk
from .strategies import library
from .technical_analysis_domain import TechnicalAnalysisRequest, assess_technical

# The same bar every strategy in this project must clear before it may propose a trade.
MIN_TRADES, MIN_EXPECTANCY_R, MIN_PROFIT_FACTOR, MIN_T = 40, 0.05, 1.10, 2.0

DEPARTMENTS: tuple[tuple[str, str], ...] = (
    ("central-super-brain", "Central Super Brain"),
    ("market-intelligence", "Market Intelligence"),
    ("technical-analysis", "Technical Analysis"),
    ("fundamental-analysis", "Fundamental Analysis"),
    ("quantitative-research", "Quantitative Research"),
    ("options-intelligence", "Options Intelligence"),
    ("futures-commodities", "Futures & Commodities"),
    ("order-flow", "Order Flow & Microstructure"),
    ("strategy-generation", "Strategy Generation"),
    ("backtesting", "Backtesting & Simulation"),
    ("risk-management", "Risk Management"),
    ("capital-allocation", "Capital Allocation"),
    ("execution", "Execution Intelligence"),
    ("ai-ml", "AI ML & Deep Learning"),
    ("probability", "Probability Intelligence"),
    ("market-cycle", "Market Cycle Intelligence"),
    ("news-events", "News & Event Intelligence"),
    ("data-engineering", "Data Engineering"),
    ("audit", "Audit & Self-Correction"),
    ("security-governance", "Security & Governance"),
    ("money-making", "Money Making Intelligence"),
)


class Status(StrEnum):
    OK = "ok"
    NO_DATA = "no_data"  # its input was not supplied
    BLOCKED = "blocked"  # it says no trade
    ERROR = "error"


class Report(Contract):
    department_id: str
    name: str
    status: Status
    summary: str
    stance: Stance = Stance.ABSTAIN
    confidence: float = Field(default=0.0, ge=0, le=1)
    metrics: dict[str, Any] = Field(default_factory=dict)


class OptionInput(Contract):
    kind: OptionKind
    strike: float = Field(gt=0)
    years: float = Field(gt=0)
    market_price: float = Field(gt=0)
    rate: float = Field(default=0.065, ge=0, le=1)


class FutureInput(Contract):
    price: float = Field(gt=0)
    expires_at: AwareDatetime


class HubRequest(Contract):
    run_id: str = Field(min_length=1, max_length=100)
    instrument: str = Field(min_length=1, max_length=100)
    venue: Venue
    timeframe: str = Field(min_length=1, max_length=20)
    bars_per_year: int = Field(default=252, ge=1, le=200_000)
    source_ref: str = Field(min_length=1, max_length=512)
    licensed: bool = Field(description="Do we have the right to use this price data?")
    bars: list[Bar] = Field(min_length=61, max_length=5000)
    max_bar_age_minutes: float = Field(default=15, gt=0, le=7 * 24 * 60)
    costs: CostSchedule
    capital: float = Field(default=2_000_000, gt=0)
    lot_size: float = Field(default=1, gt=0)
    open_risks: list[OpenRisk] = Field(default_factory=list, max_length=100)
    kill_switch: bool = False
    benchmark_closes: list[float] | None = None
    breadth: MarketBreadth | None = None
    sectors: list[SectorRelativeStrength] = Field(default_factory=list, max_length=100)
    flow: FlowFeatures | None = None
    option: OptionInput | None = None
    future: FutureInput | None = None
    fundamentals: FundamentalAnalysisRequest | None = None
    news: list[NewsItem] | None = Field(default=None, max_length=500)
    scheduled_events: list[ScheduledEvent] | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def bars_in_order(self) -> HubRequest:
        if any(b.time <= a.time for a, b in pairwise(self.bars)):
            raise ValueError("bars must be strictly increasing in time")
        if self.benchmark_closes is not None and len(self.benchmark_closes) != len(self.bars):
            raise ValueError("benchmark_closes must match bars one to one")
        return self


class HubResult(Contract):
    run_id: str
    decision: str  # NO_TRADE or PAPER_PROPOSAL
    reasons: list[str]
    proposal: TradeProposal | None
    departments: list[Report]
    input_sha256: str
    paper_only: bool = True
    human_approval_required: bool = True


class _Run:
    def __init__(self, req: HubRequest, now: datetime) -> None:
        self.req, self.now = req, now
        self.closes = [b.close for b in req.bars]
        self.age = timedelta(minutes=req.max_bar_age_minutes)
        self.done: dict[str, Report] = {}
        self.signal: Any = None  # (strategy, Signal, backtest result)
        self.results_r: dict[str, list[float]] = {}
        self.risk: Any = None
        self.lots = 0
        self.stop = self.entry = 0.0

    def _is_daily(self) -> bool:
        return self.req.timeframe.lower() in {"1d", "d", "day", "daily"}

    # ---- data and safety -------------------------------------------------------------
    def data_engineering(self) -> dict[str, Any]:
        bars, problems = self.req.bars, []
        if not self.req.licensed:
            problems.append("price data is not licensed")
        if bars[-1].time > self.now:
            problems.append("the last bar is in the future")
        elif self.now - bars[-1].time > self.age:
            problems.append("the last bar is stale")
        jumps = sum(abs(b.close / a.close - 1) > 0.35 for a, b in pairwise(bars))
        if jumps:
            problems.append(f"{jumps} price jumps above 35%: unadjusted corporate action?")
        quiet = sum(b.volume == 0 for b in bars)
        return {
            "status": Status.BLOCKED if problems else Status.OK,
            "summary": "; ".join(problems) or f"{len(bars)} clean bars",
            "metrics": {"bars": len(bars), "zero_volume_bars": quiet, "problems": problems},
        }

    def security_governance(self) -> dict[str, Any]:
        on = self.req.kill_switch
        return {
            "status": Status.BLOCKED if on else Status.OK,
            "summary": "kill switch is ON" if on else "paper mode; no broker access in this engine",
            "metrics": {"kill_switch": on, "broker_order": False, "risk_override": False},
        }

    # ---- research --------------------------------------------------------------------
    def _common(self, bars: list[Bar]) -> dict[str, Any]:
        r = self.req
        return {
            "instrument_id": r.instrument, "symbol": r.instrument[:40], "venue": r.venue,
            "timeframe": r.timeframe, "observed_at": max(self.now, bars[-1].time), "bars": bars,
        }

    def market_intelligence(self) -> dict[str, Any]:
        r = self.req
        a = assess_market(
            MarketIntelligenceRequest(
                **self._common(r.bars[-500:]), breadth=r.breadth, sector_relative_strength=r.sectors
            ),
            now=self.now, max_bar_age=self.age,
        )
        return {
            "summary": f"regime {a.regime}", "stance": a.stance, "confidence": a.confidence,
            "metrics": {"regime": a.regime, "evidence": a.evidence, "warnings": a.warnings},
        }

    def technical_analysis(self) -> dict[str, Any]:
        a = assess_technical(
            TechnicalAnalysisRequest(**self._common(self.req.bars[-1000:])),
            now=self.now, max_bar_age=self.age,
        )
        # Market Intelligence already votes with the regime formula. Using it here again would
        # count one opinion twice, so this vote comes from price against its averages.
        last, stance = self.closes[-1], Stance.NEUTRAL
        if a.stance is Stance.ABSTAIN:
            stance = Stance.ABSTAIN
        elif last > a.sma20 > a.sma50:
            stance = Stance.BULLISH
        elif last < a.sma20 < a.sma50:
            stance = Stance.BEARISH
        return {
            "summary": a.setup_label, "stance": stance,
            "confidence": 0.0 if stance is Stance.ABSTAIN else 0.5,
            "metrics": a.model_dump(
                mode="json", include={"sma20", "sma50", "atr14", "volume_ratio", "warnings"}
            ),
        }

    def fundamental_analysis(self) -> dict[str, Any] | None:
        if self.req.fundamentals is None:
            return None
        a = assess_fundamentals(self.req.fundamentals)
        return {
            "summary": f"financial quality {a.quality_score:.0f}/100 ({a.quality_label})",
            "stance": Stance.NEUTRAL, "confidence": 0.5,
            "metrics": a.model_dump(mode="json", exclude={"limitations", "source_refs"}),
        }

    def quantitative_research(self) -> dict[str, Any]:
        a = assess_quant_research(
            QuantResearchRequest(
                instrument_id=self.req.instrument, prices=self.closes,
                benchmark_prices=self.req.benchmark_closes,
                periods_per_year=self.req.bars_per_year,
            )
        )
        return {
            "summary": f"volatility {a.annualized_volatility_pct:.1f}% a year, "
            f"worst fall {a.maximum_drawdown_pct:.1f}%",
            "metrics": a.model_dump(mode="json", exclude={"methodology"}),
        }

    def options_intelligence(self) -> dict[str, Any] | None:
        o = self.req.option
        if o is None:
            return None
        spot = self.closes[-1]
        iv = implied_volatility(o.kind, o.market_price, spot, o.strike, o.years, o.rate)
        realised = self.done["quantitative-research"].metrics["annualized_volatility_pct"] / 100
        return {
            "summary": f"IV {iv:.1%} against realised {realised:.1%}",
            "metrics": {
                "implied_vol": iv, "realised_vol": realised, "iv_minus_realised": iv - realised,
                "greeks": black_scholes(
                    o.kind, spot, o.strike, o.years, o.rate, iv
                ).model_dump(),
            },
        }

    def futures_commodities(self) -> dict[str, Any] | None:
        f = self.req.future
        if f is None:
            return None
        years = (f.expires_at - self.now).total_seconds() / (365 * 86400)
        if years <= 0:
            return {"status": Status.BLOCKED, "summary": "the futures contract has expired"}
        spot = self.closes[-1]
        return {
            "summary": "premium to spot" if f.price > spot else "discount or level with spot",
            "metrics": {
                "basis": f.price - spot, "annual_carry": log(f.price / spot) / years,
                "days_to_expiry": years * 365,
            },
        }

    def order_flow(self) -> dict[str, Any] | None:
        f = self.req.flow
        if f is None:
            return None
        score = (f.depth_imbalance + f.order_flow_imbalance + f.delta_ratio) / 3
        stance = (
            Stance.BULLISH if score > 0.15 else Stance.BEARISH if score < -0.15 else Stance.NEUTRAL
        )
        return {
            "summary": f"order-flow score {score:+.2f}", "stance": stance,
            "confidence": min(1.0, abs(score)), "metrics": f.model_dump(mode="json"),
        }

    def market_cycle(self) -> dict[str, Any]:
        zone = ZoneInfo("Asia/Kolkata")
        days = [b.time.astimezone(zone).date() for b in self.req.bars] if self._is_daily() else None
        a = assess_cycles(self.closes, days)
        return {
            "summary": "a cycle passed the test" if a.proven else "no proven cycle",
            "metrics": a.model_dump(mode="json"),
        }

    def news_events(self) -> dict[str, Any] | None:
        r = self.req
        if r.news is None and r.scheduled_events is None:
            return None
        a = assess_news(r.news or [], r.scheduled_events or [], r.instrument, self.now)
        return {
            "status": Status.BLOCKED if a.blackout else Status.OK,
            "summary": "; ".join(a.blackout_reasons) or f"{len(a.used)} usable headlines",
            "metrics": a.model_dump(mode="json"),
        }

    def ai_ml(self) -> dict[str, Any]:
        a = assess_direction(self.closes[-1500:])
        stance, confidence = Stance.ABSTAIN, 0.0
        if a.useful and a.probability_up is not None:
            stance = Stance.BULLISH if a.probability_up > 0.5 else Stance.BEARISH
            confidence = min(1.0, abs(a.probability_up - 0.5) * 2)
        return {
            "summary": a.note, "stance": stance, "confidence": confidence,
            "metrics": a.model_dump(mode="json"),
        }

    def money_making(self) -> dict[str, Any] | None:
        bars = self.req.bars
        if not self._is_daily() or len(bars) < 252:
            return None  # its regimes are defined on daily bars with a year of history
        s = compute(
            Series(
                self.req.instrument, [b.time.date() for b in bars], [b.open for b in bars],
                [b.high for b in bars], [b.low for b in bars], self.closes,
                [b.volume for b in bars],
            )
        )
        trend, vol = trend_at(s, len(s) - 1), volatility_at(s, len(s) - 1)
        stance = {
            Trend.STRONG_BULL: Stance.BULLISH, Trend.BULL: Stance.BULLISH,
            Trend.STRONG_BEAR: Stance.BEARISH, Trend.BEAR: Stance.BEARISH,
            Trend.SIDEWAYS: Stance.NEUTRAL,
        }.get(trend, Stance.ABSTAIN)
        return {
            "summary": f"daily regime {trend}, volatility {vol}", "stance": stance,
            "confidence": 0.6 if trend in (Trend.STRONG_BULL, Trend.STRONG_BEAR) else 0.4,
            "metrics": {"trend": trend and str(trend), "volatility": vol and str(vol)},
        }

    # ---- strategy, proof, probability --------------------------------------------------
    def strategy_generation(self) -> dict[str, Any]:
        found = {}
        for name, factory in library().items():
            strategy = factory()
            if len(self.req.bars) >= strategy.lookback:
                hit = strategy.rule(self.req.bars[-strategy.lookback :])
                if hit is not None:
                    found[name] = (strategy, hit)
        self.found = found
        return {
            "status": Status.OK if found else Status.BLOCKED,
            "summary": ", ".join(f"{n}: {h.side}" for n, (_, h) in found.items())
            or "no strategy has a signal on the last bar",
            "metrics": {n: h.model_dump(mode="json") for n, (_, h) in found.items()},
        }

    def backtesting(self) -> dict[str, Any]:
        """Every library strategy is tested, so the luck correction counts all of them."""
        r = self.req
        config = BacktestConfig(capital=r.capital, costs=r.costs, lot_size=r.lot_size)
        table, p_values = {}, []
        for name, factory in library().items():
            result = run_backtest(r.bars, factory(), config)
            rs = [t.r_multiple for t in result.trades]
            self.results_r[name] = rs
            table[name] = result.summary()
            p_values.append(edge_p_value(rs) if len(rs) > 1 else 1.0)
        for m, p in zip(table.values(), holm_adjust(p_values), strict=True):
            m["p_after_luck_correction"] = p
            pf = m["profit_factor"]
            m["passed"] = bool(
                m["trades"] >= MIN_TRADES
                and m["expectancy_r"] >= MIN_EXPECTANCY_R
                and (pf is None or pf >= MIN_PROFIT_FACTOR)
                and (m["t_stat"] or 0) >= MIN_T
                and p < 0.05
            )
        proven = [n for n in self.found if table[n]["passed"]]
        if proven:
            best = max(proven, key=lambda n: table[n]["t_stat"])
            self.signal = self.found[best]
        ok = [n for n, m in table.items() if m["passed"]]
        return {
            "status": Status.OK if proven else Status.BLOCKED,
            "summary": f"proven on this history: {', '.join(ok) or 'none'}",
            "metrics": table,
        }

    def probability(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for name, rs in self.results_r.items():
            if len(rs) < 10:
                continue
            wins = sum(r > 0 for r in rs)
            out[name] = {
                "win_rate_95": win_rate_interval(wins, len(rs)),
                "expectancy_r_95": mean_interval(rs, draws=500),
                "fall_of_10r_in_100_trades": drawdown_risk(rs, 10, paths=300)["probability"],
            }
        if self.signal is not None:
            vol = self.done["quantitative-research"].metrics["annualized_volatility_pct"] / 100
            hit = self.signal[1]
            sign = 1 if hit.side is Side.BUY else -1
            stop = self.closes[-1] - sign * hit.stop_distance
            if vol > 0 and stop > 0:
                out["stop_touched_within_5_bars"] = touch_probability(
                    self.closes[-1], stop, 5 / self.req.bars_per_year, vol
                )
        sure = [n for n, m in out.items() if isinstance(m, dict) and m["expectancy_r_95"][0] > 0]
        return {
            "status": Status.OK if out else Status.NO_DATA,
            "summary": f"average clearly above zero: {', '.join(sure) or 'none'}"
            if out else "fewer than 10 past trades in every strategy",
            "metrics": out,
        }

    # ---- money and orders --------------------------------------------------------------
    def risk_management(self) -> dict[str, Any]:
        if self.signal is None:
            return {"status": Status.NO_DATA, "summary": "no proven trade to size"}
        r, (_, hit) = self.req, self.signal
        self.entry = self.closes[-1]
        self.stop = self.entry - (1 if hit.side is Side.BUY else -1) * hit.stop_distance
        if self.stop <= 0:
            return {"status": Status.BLOCKED, "summary": "the stop is at or below zero"}
        self.risk = evaluate_risk(
            RiskRequest(
                capital=r.capital, entry_price=self.entry, stop_price=self.stop, side=hit.side,
                quantity_multiplier=r.lot_size,
                estimated_round_trip_cost=r.costs.fixed_round_trip,
                estimated_cost_per_unit=r.costs.planned_per_unit(self.entry, self.stop),
            )
        )
        return {
            "status": Status.OK if self.risk.allowed else Status.BLOCKED,
            "summary": "; ".join(self.risk.reasons)
            or f"{self.risk.quantity} lots, planned loss {self.risk.estimated_loss:.0f}",
            "metrics": self.risk.model_dump(mode="json"),
        }

    def capital_allocation(self) -> dict[str, Any]:
        if self.risk is None or not self.risk.allowed:
            return {"status": Status.NO_DATA, "summary": "no approved trade to fund"}
        got = allocate(
            [
                AllocationRequest(
                    trade_id=self.req.run_id, instrument=self.req.instrument,
                    lots=self.risk.quantity, planned_loss=self.risk.estimated_loss,
                    notional=self.risk.units * self.entry,
                )
            ],
            AllocationLimits(capital=self.req.capital), self.req.open_risks,
        )[0]
        self.lots = got.lots
        return {
            "status": Status.OK if got.lots else Status.BLOCKED,
            "summary": f"{got.lots} of {self.risk.quantity} lots; {'; '.join(got.reasons)}",
            "metrics": got.model_dump(mode="json"),
        }

    def consensus(self) -> tuple[list[str], dict[str, Any]]:
        voters = (
            "market-intelligence", "technical-analysis", "order-flow", "ai-ml", "money-making",
        )
        findings = [
            AgentFinding(
                agent_id=i, summary=r.summary, stance=r.stance, confidence=r.confidence,
                veto=False,
            )
            for i in voters
            if (r := self.done[i]).stance is not Stance.ABSTAIN
        ]
        c = build_consensus(findings, quorum=2)
        reasons = [
            f"{r.name}: {r.summary}"
            for r in self.done.values()
            if r.status in (Status.BLOCKED, Status.ERROR)
        ]
        if self.signal is not None:
            want = Stance.BULLISH if self.signal[1].side is Side.BUY else Stance.BEARISH
            against = Stance.BEARISH if want is Stance.BULLISH else Stance.BULLISH
            if c.stance in (against, Stance.ABSTAIN):
                reasons.append(f"departments do not support a {want} trade ({c.stance})")
        return reasons, {
            "summary": f"{len(findings)} departments voted; consensus {c.stance}",
            "stance": c.stance, "confidence": c.agreement, "metrics": c.model_dump(mode="json"),
        }


def run_hub(
    request: HubRequest, *, now: datetime | None = None, audit: AuditLog | None = None
) -> HubResult:
    now = now or utc_now()
    if now.tzinfo is None:
        raise ValueError("now must be timezone-aware")
    run, names = _Run(request, now), dict(DEPARTMENTS)
    body = json.dumps(request.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(body.encode()).hexdigest()

    def record(key: str, step: Callable[[], dict[str, Any] | None]) -> None:
        try:
            got = step() or {"status": Status.NO_DATA, "summary": "its input was not supplied"}
        except Exception as exc:  # one broken department must stop the trade, not the report
            got = {"status": Status.ERROR, "summary": f"{type(exc).__name__}: {exc}"[:300]}
        run.done[key] = Report(
            **{"department_id": key, "name": names[key], "status": Status.OK} | got
        )

    run.found = {}
    for key, step in (
        ("data-engineering", run.data_engineering),
        ("security-governance", run.security_governance),
        ("market-intelligence", run.market_intelligence),
        ("technical-analysis", run.technical_analysis),
        ("fundamental-analysis", run.fundamental_analysis),
        ("quantitative-research", run.quantitative_research),
        ("options-intelligence", run.options_intelligence),
        ("futures-commodities", run.futures_commodities),
        ("order-flow", run.order_flow),
        ("market-cycle", run.market_cycle),
        ("news-events", run.news_events),
        ("ai-ml", run.ai_ml),
        ("money-making", run.money_making),
        ("strategy-generation", run.strategy_generation),
        ("backtesting", run.backtesting),
        ("probability", run.probability),
        ("risk-management", run.risk_management),
        ("capital-allocation", run.capital_allocation),
    ):
        record(key, step)

    reasons, central = run.consensus()
    record("central-super-brain", lambda: central)
    proposal = None
    if not reasons and run.signal is not None and run.lots > 0:
        strategy, hit = run.signal
        proposal = TradeProposal(
            proposal_id=request.run_id, instrument=request.instrument, side=hit.side,
            entry_price=run.entry, stop_price=run.stop, lots=run.lots, lot_size=request.lot_size,
            estimated_loss=run.done["capital-allocation"].metrics["planned_loss"],
            strategy=strategy.name, strategy_version=strategy.version,
            expires_at=now + timedelta(minutes=5),
        )
    elif not reasons:
        reasons = ["no sized trade came out of the risk and allocation steps"]
    record(
        "execution",
        lambda: {"summary": "paper proposal ready; waiting for your Yes/No"}
        if proposal else {"status": Status.NO_DATA, "summary": "nothing to execute"},
    )

    def write_audit() -> dict[str, Any]:
        log_ = audit if audit is not None else AuditLog()
        log_.record(
            "hub_run", request.run_id, input_sha256=digest,
            decision="PAPER_PROPOSAL" if proposal else "NO_TRADE", reasons=reasons,
            proposal_hash=proposal.digest if proposal else None,
        )
        intact = log_.verify()
        return {
            "status": Status.OK if intact else Status.ERROR,
            "summary": "run recorded; log intact" if intact else "the audit log was changed",
            "metrics": {"input_sha256": digest, "entries": len(log_.entries)},
        }

    record("audit", write_audit)
    if run.done["audit"].status is not Status.OK:  # no record, no trade
        proposal, reasons = None, [*reasons, "the run could not be recorded"]
    return HubResult(
        run_id=request.run_id, decision="PAPER_PROPOSAL" if proposal else "NO_TRADE",
        reasons=reasons, proposal=proposal, departments=[run.done[k] for k, _ in DEPARTMENTS],
        input_sha256=digest,
    )
