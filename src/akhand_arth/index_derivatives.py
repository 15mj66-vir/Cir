"""NSE index-derivatives domain, hybrid selector and paper-only execution.

This is a paper/research boundary. Quotes must be explicitly entitled and
exchange/vendor sourced; synthetic data is suitable for tests/backtests only.
Every new position requires a hash-bound human YES and a signed independent
Risk Guardian approval. Live broker routing is intentionally absent.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from math import isfinite
from pathlib import Path
from statistics import median
from threading import RLock
from typing import Literal
from uuid import uuid4

from pydantic import AwareDatetime, Field, model_validator

from .audit import AuditLog
from .bars import Bar
from .contracts import MAX_RISK_FRACTION, Contract, Side, utc_now
from .indicators import Regime, atr, classify_regime
from .options import Leg, analyse_payoff
from .risk import evaluate_risk
from .risk_guardian import GuardianVerdict, RiskGuardian


class IndexUnderlying(StrEnum):
    NIFTY = "NIFTY"
    BANKNIFTY = "BANKNIFTY"


class DerivativeType(StrEnum):
    FUTIDX = "FUTIDX"
    OPTIDX = "OPTIDX"


class OptionRight(StrEnum):
    CALL = "CE"
    PUT = "PE"


class StrategyFamily(StrEnum):
    TREND_PULLBACK = "trend-pullback"
    LIQUIDITY_SWEEP = "liquidity-sweep"
    BREAKOUT_RETEST = "breakout-retest"
    CALL_DEBIT_SPREAD = "call-debit-spread"
    PUT_DEBIT_SPREAD = "put-debit-spread"
    PUT_CREDIT_SPREAD = "put-credit-spread"
    CALL_CREDIT_SPREAD = "call-credit-spread"


class Direction(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    NEUTRAL = "neutral"


class Decision(StrEnum):
    YES = "yes"
    NO = "no"


class DerivativeContract(Contract):
    instrument_id: str = Field(min_length=1)
    symbol: str = Field(min_length=1)
    underlying: IndexUnderlying
    venue: Literal["NSE"] = "NSE"
    segment: Literal["FNO"] = "FNO"
    derivative_type: DerivativeType
    expiry: date
    lot_size: int = Field(gt=0)
    tick_size: Decimal = Field(gt=0)
    master_as_of: date
    master_source: str = Field(min_length=1)
    master_entitled: bool = False
    effective_from: date
    effective_to: date | None = None
    strike: Decimal | None = Field(default=None, gt=0)
    option_right: OptionRight | None = None

    @model_validator(mode="after")
    def consistent_contract(self) -> DerivativeContract:
        is_option = self.derivative_type is DerivativeType.OPTIDX
        if is_option != (self.strike is not None and self.option_right is not None):
            raise ValueError("OPTIDX requires strike and CE/PE; FUTIDX must not have either")
        if self.expiry < self.master_as_of:
            raise ValueError("contract expiry precedes instrument-master date")
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to precedes effective_from")
        return self

    def valid_on(self, day: date) -> bool:
        return self.effective_from <= day and (
            self.effective_to is None or day <= self.effective_to
        ) and self.expiry >= day


class DerivativeQuote(Contract):
    instrument_id: str
    event_time: AwareDatetime
    received_at: AwareDatetime
    bid: float = Field(gt=0)
    ask: float = Field(gt=0)
    bid_size: int = Field(ge=0)
    ask_size: int = Field(ge=0)
    volume: int = Field(ge=0)
    open_interest: int = Field(ge=0)
    change_in_open_interest: int
    implied_volatility: float | None = Field(default=None, ge=0, le=10)
    source_id: str = Field(min_length=1)
    provenance: Literal["exchange", "vendor", "synthetic"]
    entitled: bool = False

    @model_validator(mode="after")
    def coherent_quote(self) -> DerivativeQuote:
        if self.bid >= self.ask:
            raise ValueError("quote must have a positive bid/ask spread")
        if self.received_at < self.event_time:
            raise ValueError("received_at cannot precede event_time")
        return self

    def problems(
        self, now: datetime, max_age: timedelta, max_spread_fraction: float = 0.03
    ) -> list[str]:
        reasons: list[str] = []
        if self.provenance not in {"exchange", "vendor"}:
            reasons.append("quote is not exchange/vendor sourced")
        if not self.entitled:
            reasons.append("quote data entitlement is not verified")
        age = now - self.event_time
        if age < timedelta(0) or age > max_age:
            reasons.append("quote is future-dated or stale")
        if self.bid_size <= 0 or self.ask_size <= 0:
            reasons.append("quote has no two-sided displayed size")
        if (self.ask - self.bid) / ((self.ask + self.bid) / 2) > max_spread_fraction:
            reasons.append("bid/ask spread exceeds liquidity threshold")
        return reasons


class SpreadLeg(Contract):
    contract_id: str
    kind: Literal["future", "call", "put"]
    side: Side
    strike: float = Field(default=0, ge=0)
    entry_price: float = Field(gt=0)
    lot_size: int = Field(gt=0)


class StrategyCandidate(Contract):
    family: StrategyFamily
    underlying: IndexUnderlying
    direction: Direction
    legs: tuple[SpreadLeg, ...] = Field(min_length=1, max_length=4)
    expiry: date
    score: float = Field(ge=0, le=1)
    rationale: str
    entry_reference: float = Field(gt=0)
    stop_reference: float | None = Field(default=None, gt=0)
    max_loss_per_lot: float = Field(gt=0)
    max_profit_per_lot: float | None = Field(default=None, ge=0)
    breakevens: tuple[float, ...] = ()
    evidence_sources: tuple[str, ...] = ()


class HybridSelection(Contract):
    underlying: IndexUnderlying
    regime: Regime
    volatility_expansion: bool
    candidates: tuple[StrategyCandidate, ...]
    selected: StrategyCandidate | None
    no_trade: bool
    reasons: tuple[str, ...] = ()


class IndexTradeProposal(Contract):
    proposal_id: str
    underlying: IndexUnderlying
    family: StrategyFamily
    legs: tuple[SpreadLeg, ...] = Field(min_length=1, max_length=4)
    expiry: date
    lots: int = Field(gt=0)
    capital_inr: float = Field(gt=0)
    risk_fraction: float = Field(gt=0, le=MAX_RISK_FRACTION)
    max_planned_loss_inr: float = Field(gt=0)
    max_loss_per_lot_inr: float = Field(gt=0)
    estimated_cost_per_lot_inr: float = Field(ge=0)
    fixed_round_trip_cost_inr: float = Field(ge=0)
    estimated_total_loss_inr: float = Field(gt=0)
    evidence_sources: tuple[str, ...] = ()
    created_at: AwareDatetime
    expires_at: AwareDatetime

    @model_validator(mode="after")
    def proposal_timing(self) -> IndexTradeProposal:
        if self.expires_at <= self.created_at:
            raise ValueError("proposal expiry must follow creation")
        return self

    @property
    def digest(self) -> str:
        return self.stable_digest()

    def stable_digest(self) -> str:
        import hashlib
        import json

        body = self.model_dump(mode="json")
        return hashlib.sha256(
            json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()


class HumanApproval(Contract):
    proposal_id: str
    proposal_hash: str
    decision: Decision
    approver: str = Field(min_length=1)
    decided_at: AwareDatetime


class PaperOrderState(StrEnum):
    AWAITING_QUOTES = "awaiting_quotes"
    FILLED = "filled"
    CANCELLED = "cancelled"
    CLOSED = "closed"


@dataclass
class IndexPaperOrder:
    proposal: IndexTradeProposal
    state: PaperOrderState = PaperOrderState.AWAITING_QUOTES
    entry_cashflow_inr: float | None = None
    filled_at: datetime | None = None


@dataclass
class IndexPaperPosition:
    proposal: IndexTradeProposal
    entry_cashflow_inr: float
    opened_at: datetime


def _quote_map(quotes: Sequence[DerivativeQuote]) -> dict[str, DerivativeQuote]:
    result = {quote.instrument_id: quote for quote in quotes}
    if len(result) != len(quotes):
        raise ValueError("duplicate quote instrument_id")
    return result


def _volatility_is_expanding(bars: Sequence[Bar]) -> bool:
    if len(bars) < 50:
        return False
    values = [atr(bars[i - 15 : i + 1], 14) for i in range(len(bars) - 12, len(bars))]
    if len(values) < 4:
        return False
    baseline = median(values[:-1])
    return baseline > 0 and values[-1] >= 1.25 * baseline


def _eligible_quote(
    quote: DerivativeQuote | None,
    now: datetime,
    max_quote_age: timedelta,
    max_spread_fraction: float,
) -> bool:
    return quote is not None and not quote.problems(now, max_quote_age, max_spread_fraction)


def _option_vertical(
    family: StrategyFamily,
    underlying: IndexUnderlying,
    option_contracts: Sequence[DerivativeContract],
    quotes: dict[str, DerivativeQuote],
    spot: float,
    now: datetime,
    max_quote_age: timedelta,
    max_spread_fraction: float,
    evidence_sources: tuple[str, ...],
) -> StrategyCandidate | None:
    right = OptionRight.CALL if family in {
        StrategyFamily.CALL_DEBIT_SPREAD, StrategyFamily.CALL_CREDIT_SPREAD
    } else OptionRight.PUT
    eligible = [
        contract for contract in option_contracts
        if contract.underlying is underlying
        and contract.derivative_type is DerivativeType.OPTIDX
        and contract.option_right is right
        and contract.valid_on(now.date())
        and _eligible_quote(
            quotes.get(contract.instrument_id), now, max_quote_age, max_spread_fraction
        )
    ]
    if len(eligible) < 2:
        return None
    expiry = min(c.expiry for c in eligible)
    same_expiry = sorted(
        (c for c in eligible if c.expiry == expiry),
        key=lambda c: float(c.strike or 0),
    )
    pairs = [
        (low, high) for low, high in zip(same_expiry, same_expiry[1:], strict=False)
        if low.lot_size == high.lot_size and low.strike != high.strike
    ]
    def distance_from_spot(pair: tuple[DerivativeContract, DerivativeContract]) -> float:
        midpoint = (float(pair[0].strike) + float(pair[1].strike)) / 2
        return abs(midpoint - spot)

    if family is StrategyFamily.PUT_CREDIT_SPREAD:
        pairs = [(low, high) for low, high in pairs if float(high.strike) < spot]
        if pairs:
            low, high = max(pairs, key=lambda pair: float(pair[1].strike))
            buy_contract, sell_contract = low, high
            buy_side, sell_side = Side.BUY, Side.SELL
            direction = Direction.BULLISH
        else:
            return None
    elif family is StrategyFamily.CALL_CREDIT_SPREAD:
        pairs = [(low, high) for low, high in pairs if float(low.strike) > spot]
        if pairs:
            low, high = min(pairs, key=lambda pair: float(pair[0].strike))
            buy_contract, sell_contract = high, low
            buy_side, sell_side = Side.BUY, Side.SELL
            direction = Direction.BEARISH
        else:
            return None
    elif family is StrategyFamily.CALL_DEBIT_SPREAD:
        low, high = min(pairs, key=distance_from_spot)
        buy_contract, sell_contract = low, high
        buy_side, sell_side = Side.BUY, Side.SELL
        direction = Direction.BULLISH
    else:  # PUT_DEBIT_SPREAD
        low, high = min(pairs, key=distance_from_spot)
        buy_contract, sell_contract = high, low
        buy_side, sell_side = Side.BUY, Side.SELL
        direction = Direction.BEARISH

    buy_quote, sell_quote = quotes[buy_contract.instrument_id], quotes[sell_contract.instrument_id]
    debit = buy_quote.ask - sell_quote.bid
    width = abs(float(buy_contract.strike) - float(sell_contract.strike))
    is_credit = family in {StrategyFamily.PUT_CREDIT_SPREAD, StrategyFamily.CALL_CREDIT_SPREAD}
    if (is_credit and not 0 < -debit < width) or (not is_credit and not 0 < debit < width):
        return None
    lot = buy_contract.lot_size
    legs = (
        SpreadLeg(
            contract_id=buy_contract.instrument_id,
            kind="call" if right is OptionRight.CALL else "put",
            side=buy_side,
            strike=float(buy_contract.strike),
            entry_price=buy_quote.ask,
            lot_size=lot,
        ),
        SpreadLeg(
            contract_id=sell_contract.instrument_id,
            kind="call" if right is OptionRight.CALL else "put",
            side=sell_side,
            strike=float(sell_contract.strike),
            entry_price=sell_quote.bid,
            lot_size=lot,
        ),
    )
    payoff = analyse_payoff([
        Leg(
            kind=leg.kind, side=leg.side, price=leg.entry_price,
            strike=leg.strike, units=lot,
        ) for leg in legs
    ])
    if payoff.max_loss is None or abs(payoff.max_loss) <= 0:
        return None
    return StrategyCandidate(
        family=family,
        underlying=underlying,
        direction=direction,
        legs=legs,
        expiry=expiry,
        score=0.72,
        rationale=(
            "liquid, same-expiry, defined-risk vertical spread selected from "
            "executable bid/ask quotes"
        ),
        entry_reference=abs(debit),
        max_loss_per_lot=abs(payoff.max_loss),
        max_profit_per_lot=payoff.max_profit,
        breakevens=payoff.breakevens,
        evidence_sources=tuple(sorted(set(evidence_sources) | {
            buy_contract.master_source, sell_contract.master_source,
            buy_quote.source_id, sell_quote.source_id,
        })),
    )


def select_hybrid(
    bars: Sequence[Bar],
    contracts: Sequence[DerivativeContract],
    quotes: Sequence[DerivativeQuote],
    *,
    underlying: IndexUnderlying,
    spot: float,
    now: datetime,
    max_quote_age: timedelta = timedelta(seconds=30),
    max_spread_fraction: float = 0.03,
    bars_source_id: str = "",
    bars_provenance: Literal["exchange", "vendor", "synthetic"] = "synthetic",
    bars_entitled: bool = False,
) -> HybridSelection:
    """Select only evidence-backed candidates; UNKNOWN or missing data returns NO TRADE."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("selection clock must be timezone-aware")
    if spot <= 0:
        raise ValueError("spot must be positive")
    if not bars_source_id or bars_provenance not in {"exchange", "vendor"} or not bars_entitled:
        return HybridSelection(
            underlying=underlying, regime=Regime.UNKNOWN, volatility_expansion=False,
            candidates=(), selected=None, no_trade=True,
            reasons=("index-bar provenance or data entitlement is not verified",),
        )
    if len(bars) < 60:
        return HybridSelection(
            underlying=underlying, regime=Regime.UNKNOWN, volatility_expansion=False,
            candidates=(),
            selected=None,
            no_trade=True,
            reasons=("at least 60 completed bars are required",),
        )
    if any(bars[i].time <= bars[i - 1].time for i in range(1, len(bars))):
        raise ValueError("bars must be strictly increasing")
    if bars[-1].time > now:
        return HybridSelection(
            underlying=underlying, regime=Regime.UNKNOWN, volatility_expansion=False,
            candidates=(),
            selected=None,
            no_trade=True,
            reasons=("latest bar is not completed at selection time",),
        )
    regime = classify_regime(bars, n=20)
    vol_expansion = _volatility_is_expanding(bars)
    quote_index = _quote_map(quotes)
    contracts_today = [
        c for c in contracts
        if c.underlying is underlying and c.valid_on(now.date())
        and c.master_entitled and c.master_source.strip()
    ]
    candidates: list[StrategyCandidate] = []
    reasons: list[str] = []

    if regime in {Regime.UP, Regime.DOWN, Regime.RANGE}:
        from .strategies import library

        futures = [
            c for c in contracts_today if c.derivative_type is DerivativeType.FUTIDX
        ]
        futures.sort(key=lambda c: c.expiry)
        future = futures[0] if futures else None
        future_quote = quote_index.get(future.instrument_id) if future else None
        future_ok = _eligible_quote(future_quote, now, max_quote_age, max_spread_fraction)
        if future_ok and future is not None and future_quote is not None:
            for name, factory in library().items():
                strategy = factory()
                signal = strategy.rule(bars[-strategy.lookback:])
                if signal is None:
                    continue
                if name == "trend-pullback" and regime not in {Regime.UP, Regime.DOWN}:
                    continue
                side = signal.side
                entry = future_quote.ask if side is Side.BUY else future_quote.bid
                stop = (
                    entry - signal.stop_distance
                    if side is Side.BUY
                    else entry + signal.stop_distance
                )
                if stop <= 0:
                    continue
                candidates.append(StrategyCandidate(
                    family=StrategyFamily(name),
                    underlying=underlying,
                    direction=Direction.BULLISH if side is Side.BUY else Direction.BEARISH,
                    legs=(SpreadLeg(
                        contract_id=future.instrument_id, kind="future", side=side,
                        entry_price=entry, lot_size=future.lot_size,
                    ),),
                    expiry=future.expiry,
                    score=0.76 if name == "trend-pullback" else 0.70,
                    rationale=signal.reason,
                    entry_reference=entry,
                    stop_reference=stop,
                    max_loss_per_lot=signal.stop_distance * future.lot_size,
                    evidence_sources=(bars_source_id, future.master_source, future_quote.source_id),
                ))
        else:
            reasons.append("eligible, licensed, fresh index-futures quote is unavailable")

    option_specs = [c for c in contracts_today if c.derivative_type is DerivativeType.OPTIDX]
    option_families: list[StrategyFamily] = []
    if regime is Regime.UP:
        option_families.append(StrategyFamily.CALL_DEBIT_SPREAD)
    elif regime is Regime.DOWN:
        option_families.append(StrategyFamily.PUT_DEBIT_SPREAD)
    elif regime is Regime.RANGE and not vol_expansion:
        option_families.extend([
            StrategyFamily.PUT_CREDIT_SPREAD, StrategyFamily.CALL_CREDIT_SPREAD
        ])
    elif vol_expansion and regime is Regime.UP:
        option_families.append(StrategyFamily.CALL_DEBIT_SPREAD)
    elif vol_expansion and regime is Regime.DOWN:
        option_families.append(StrategyFamily.PUT_DEBIT_SPREAD)

    for family in option_families:
        candidate = _option_vertical(
            family, underlying, option_specs, quote_index, spot, now,
            max_quote_age, max_spread_fraction,
            (bars_source_id,),
        )
        if candidate is not None:
            if vol_expansion and family in {
                StrategyFamily.CALL_DEBIT_SPREAD, StrategyFamily.PUT_DEBIT_SPREAD
            }:
                candidate = candidate.model_copy(update={"score": 0.80})
            candidates.append(candidate)
        else:
            reasons.append(f"no eligible quotes for {family.value}")

    candidates.sort(key=lambda item: (-item.score, item.family.value))
    selected = candidates[0] if candidates else None
    fallback_reasons = () if selected else ("no strategy passed its setup and data gates",)
    return HybridSelection(
        underlying=underlying,
        regime=regime,
        volatility_expansion=vol_expansion,
        candidates=tuple(candidates),
        selected=selected,
        no_trade=selected is None,
        reasons=tuple(reasons) if reasons else fallback_reasons,
    )


def build_index_proposal(
    candidate: StrategyCandidate,
    *,
    capital_inr: float = 2_000_000,
    estimated_cost_per_lot_inr: float,
    fixed_round_trip_cost_inr: float,
    now: datetime,
    proposal_id: str | None = None,
    risk_fraction: float = MAX_RISK_FRACTION,
    approval_window: timedelta = timedelta(minutes=5),
) -> tuple[IndexTradeProposal, float]:
    """Size in whole lots using max loss per lot plus all estimated costs."""
    from .contracts import RiskRequest

    if estimated_cost_per_lot_inr < 0 or fixed_round_trip_cost_inr < 0:
        raise ValueError("estimated costs cannot be negative")
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("proposal time must be timezone-aware")
    if risk_fraction <= 0 or risk_fraction > MAX_RISK_FRACTION:
        raise ValueError("planned risk cannot exceed 0.5%")
    request = RiskRequest(
        capital=capital_inr,
        risk_fraction=risk_fraction,
        entry_price=candidate.max_loss_per_lot + 1,
        stop_price=1,
        side=Side.BUY,
        quantity_multiplier=1,
        estimated_round_trip_cost=fixed_round_trip_cost_inr,
        estimated_cost_per_unit=estimated_cost_per_lot_inr,
    )
    risk = evaluate_risk(request)
    if not risk.allowed:
        raise ValueError("Risk Guardian pre-check denied sizing: " + "; ".join(risk.reasons))
    lot_size = candidate.legs[0].lot_size
    if any(leg.lot_size != lot_size for leg in candidate.legs):
        raise ValueError("all legs in a strategy must use the same lot size")
    total = risk.estimated_loss
    proposal = IndexTradeProposal(
        proposal_id=proposal_id or str(uuid4()),
        underlying=candidate.underlying,
        family=candidate.family,
        legs=candidate.legs,
        expiry=candidate.expiry,
        lots=risk.quantity,
        capital_inr=capital_inr,
        risk_fraction=risk_fraction,
        max_planned_loss_inr=capital_inr * risk_fraction,
        max_loss_per_lot_inr=candidate.max_loss_per_lot,
        estimated_cost_per_lot_inr=estimated_cost_per_lot_inr,
        fixed_round_trip_cost_inr=fixed_round_trip_cost_inr,
        estimated_total_loss_inr=total,
        evidence_sources=candidate.evidence_sources,
        created_at=now,
        expires_at=now + approval_window,
    )
    return proposal, total


class IndexPaperExecutor:
    """Atomic multi-leg paper executor; no live broker transport is implemented."""

    def __init__(
        self,
        *,
        capital_inr: float,
        risk_guardian: RiskGuardian,
        audit: AuditLog | None = None,
        clock=utc_now,
        max_approval_age: timedelta = timedelta(minutes=5),
        state_path: str | Path | None = None,
    ) -> None:
        if capital_inr <= 0:
            raise ValueError("paper capital must be positive")
        self.capital_inr = capital_inr
        self.guardian = risk_guardian
        self._state_path = Path(state_path) if state_path is not None else None
        audit_path = self._state_path.with_suffix(".audit.jsonl") if self._state_path else None
        self.audit = audit or AuditLog(audit_path)
        self.clock = clock
        self.max_approval_age = max_approval_age
        self.orders: dict[str, IndexPaperOrder] = {}
        self.positions: dict[str, IndexPaperPosition] = {}
        self.decisions: dict[str, HumanApproval] = {}
        self.realised_pnl_inr = 0.0
        self._killed = False
        self._lock = RLock()
        if self._state_path is not None:
            self._restore_state()

    def _persist_state(self) -> None:
        """Atomically save the paper ledger to SQLite before returning success."""
        if self._state_path is None:
            return
        payload = {
            "version": 1,
            "capital_inr": self.capital_inr,
            "killed": self._killed,
            "realised_pnl_inr": self.realised_pnl_inr,
            "decisions": [
                record.model_dump(mode="json") for record in self.decisions.values()
            ],
            "orders": [
                {
                    "proposal": order.proposal.model_dump(mode="json"),
                    "state": order.state.value,
                    "entry_cashflow_inr": order.entry_cashflow_inr,
                    "filled_at": order.filled_at.isoformat() if order.filled_at else None,
                }
                for order in self.orders.values()
            ],
            "positions": [
                {
                    "proposal_id": key,
                    "entry_cashflow_inr": position.entry_cashflow_inr,
                    "opened_at": position.opened_at.isoformat(),
                }
                for key, position in self.positions.items()
            ],
        }
        encoded = json.dumps(
            payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        )
        self._state_path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self._state_path)) as db:
            with db:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS index_paper_state "
                    "(id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)"
                )
                db.execute(
                    "INSERT INTO index_paper_state(id, payload) VALUES (1, ?) "
                    "ON CONFLICT(id) DO UPDATE SET payload = excluded.payload",
                    (encoded,),
                )

    def _restore_state(self) -> None:
        """Restore and validate the full order/position ledger; corruption fails closed."""
        assert self._state_path is not None
        if not self._state_path.exists():
            return
        try:
            with closing(sqlite3.connect(self._state_path)) as db:
                with db:
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS index_paper_state "
                        "(id INTEGER PRIMARY KEY CHECK (id = 1), payload TEXT NOT NULL)"
                    )
                    row = db.execute(
                        "SELECT payload FROM index_paper_state WHERE id = 1"
                    ).fetchone()
            if row is None:
                return

            def reject_constant(value: str):
                raise ValueError(f"non-finite value in paper state: {value}")

            payload = json.loads(row[0], parse_constant=reject_constant)
            if not isinstance(payload, dict):
                raise ValueError("persisted paper state root must be an object")
            if payload.get("version") != 1:
                raise ValueError("unsupported index paper state version")
            stored_capital = float(payload["capital_inr"])
            if not isfinite(stored_capital) or abs(stored_capital - self.capital_inr) > 1e-6:
                raise ValueError("persisted paper capital does not match configured capital")
            if not isinstance(payload["killed"], bool):
                raise ValueError("persisted kill-switch state must be boolean")
            realised = float(payload["realised_pnl_inr"])
            if not isfinite(realised):
                raise ValueError("persisted realised PnL must be finite")

            decisions: dict[str, HumanApproval] = {}
            for raw in payload["decisions"]:
                record = HumanApproval.model_validate(raw)
                if record.proposal_id in decisions:
                    raise ValueError("duplicate persisted human decision")
                decisions[record.proposal_id] = record

            orders: dict[str, IndexPaperOrder] = {}
            for raw in payload["orders"]:
                proposal = IndexTradeProposal.model_validate(raw["proposal"])
                key = proposal.proposal_id
                if key in orders:
                    raise ValueError("duplicate persisted paper order")
                state = PaperOrderState(raw["state"])
                cashflow = raw["entry_cashflow_inr"]
                if cashflow is not None and not isfinite(float(cashflow)):
                    raise ValueError("persisted paper cashflow must be finite")
                filled_at = (
                    datetime.fromisoformat(raw["filled_at"]) if raw["filled_at"] else None
                )
                if filled_at is not None and filled_at.tzinfo is None:
                    raise ValueError("persisted fill timestamp must be timezone-aware")
                orders[key] = IndexPaperOrder(
                    proposal=proposal,
                    state=state,
                    entry_cashflow_inr=float(cashflow) if cashflow is not None else None,
                    filled_at=filled_at,
                )

            positions: dict[str, IndexPaperPosition] = {}
            for raw in payload["positions"]:
                key = raw["proposal_id"]
                order = orders.get(key)
                if order is None or order.state is not PaperOrderState.FILLED:
                    raise ValueError("persisted position has no matching filled order")
                cashflow = float(raw["entry_cashflow_inr"])
                opened_at = datetime.fromisoformat(raw["opened_at"])
                if not isfinite(cashflow) or opened_at.tzinfo is None:
                    raise ValueError("persisted position fields are invalid")
                positions[key] = IndexPaperPosition(order.proposal, cashflow, opened_at)
            filled = {
                key for key, order in orders.items() if order.state is PaperOrderState.FILLED
            }
            if filled != set(positions):
                raise ValueError("filled paper orders and persisted positions do not reconcile")
            self.decisions = decisions
            self.orders = orders
            self.positions = positions
            self._killed = payload["killed"]
            self.realised_pnl_inr = realised
        except (AttributeError, KeyError, TypeError, ValueError, sqlite3.DatabaseError) as exc:
            raise ValueError(f"cannot restore index paper state: {exc}") from exc

    @property
    def killed(self) -> bool:
        return self._killed

    def decide(
        self, proposal: IndexTradeProposal, decision: Decision, *, approver: str
    ) -> HumanApproval:
        now = self.clock()
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("approval clock must be timezone-aware")
        if now >= proposal.expires_at:
            raise ValueError("proposal expired before human decision")
        if not approver.strip():
            raise ValueError("approver identity is required")
        with self._lock:
            if proposal.proposal_id in self.decisions:
                raise ValueError("proposal already has a final YES/NO decision")
            approval = HumanApproval(
                proposal_id=proposal.proposal_id,
                proposal_hash=proposal.digest,
                decision=decision,
                approver=approver.strip(),
                decided_at=now,
            )
            self.decisions[proposal.proposal_id] = approval
            try:
                self._persist_state()
            except Exception:
                self.decisions.pop(proposal.proposal_id, None)
                raise
            self.audit.record(
                "index_paper_human_decision", proposal.proposal_id, approver.strip(),
                proposal_hash=proposal.digest, decision=decision.value,
            )
            return approval

    def submit(
        self,
        proposal: IndexTradeProposal,
        approval: HumanApproval,
        guardian_verdict: GuardianVerdict,
    ) -> IndexPaperOrder:
        now = self.clock()
        with self._lock:
            if self._killed:
                raise ValueError("paper kill switch is active")
            if proposal.proposal_id in self.orders:
                raise ValueError("proposal has already been submitted")
            stored = self.decisions.get(proposal.proposal_id)
            if stored is None or stored != approval:
                raise ValueError("human YES/NO decision is not in the local approval ledger")
            if approval.decision is not Decision.YES:
                raise ValueError("human decision was NO; no paper order may be submitted")
            if approval.proposal_hash != proposal.digest:
                raise ValueError("human approval hash does not match this proposal")
            if not timedelta(0) <= now - approval.decided_at <= self.max_approval_age:
                raise ValueError("human approval is stale or future-dated")
            if now >= proposal.expires_at:
                raise ValueError("proposal expired")
            if abs(proposal.capital_inr - self.capital_inr) > 1e-6:
                raise ValueError("proposal paper capital does not match this paper account")
            self.guardian.verify(proposal.digest, guardian_verdict)
            from .contracts import RiskRequest

            request = RiskRequest(
                capital=self.capital_inr,
                risk_fraction=proposal.risk_fraction,
                entry_price=proposal.max_loss_per_lot_inr + 1,
                stop_price=1,
                side=Side.BUY,
                quantity_multiplier=1,
                estimated_round_trip_cost=proposal.fixed_round_trip_cost_inr,
                estimated_cost_per_unit=proposal.estimated_cost_per_lot_inr,
            )
            risk = evaluate_risk(request)
            if not risk.allowed or proposal.lots > risk.quantity:
                raise ValueError("independent risk sizing denied this proposal")
            expected = (
                proposal.max_loss_per_lot_inr + proposal.estimated_cost_per_lot_inr
            ) * proposal.lots + proposal.fixed_round_trip_cost_inr
            if expected > proposal.max_planned_loss_inr + 1e-6:
                raise ValueError("planned loss exceeds 0.5% per-trade risk ceiling")
            if abs(expected - proposal.estimated_total_loss_inr) > 1e-5:
                raise ValueError("proposal risk arithmetic does not reconcile")
            order = IndexPaperOrder(proposal=proposal)
            self.orders[proposal.proposal_id] = order
            try:
                self._persist_state()
            except Exception:
                self.orders.pop(proposal.proposal_id, None)
                raise
            self.audit.record(
                "index_paper_order_submitted", proposal.proposal_id, approval.approver,
                proposal_hash=proposal.digest, lots=proposal.lots,
                planned_loss_inr=expected, guardian_id=guardian_verdict.guardian_id,
            )
            return order

    @staticmethod
    def _checked_prices(
        proposal: IndexTradeProposal,
        quotes: dict[str, DerivativeQuote],
        now: datetime,
        max_quote_age: timedelta,
        closing: bool = False,
    ) -> list[tuple[SpreadLeg, DerivativeQuote, float]]:
        checked = []
        for leg in proposal.legs:
            quote = quotes.get(leg.contract_id)
            if quote is None:
                raise ValueError(f"missing quote for {leg.contract_id}")
            problems = quote.problems(now, max_quote_age)
            if problems:
                raise ValueError(f"{leg.contract_id}: " + "; ".join(problems))
            if closing:
                price = quote.bid if leg.side is Side.BUY else quote.ask
                available = quote.bid_size if leg.side is Side.BUY else quote.ask_size
            else:
                price = quote.ask if leg.side is Side.BUY else quote.bid
                available = quote.ask_size if leg.side is Side.BUY else quote.bid_size
            required = proposal.lots * leg.lot_size
            if available < required:
                raise ValueError(f"insufficient displayed size for {leg.contract_id}")
            checked.append((leg, quote, price))
        return checked

    def fill(
        self,
        proposal_id: str,
        quotes: Sequence[DerivativeQuote],
        *,
        now: datetime | None = None,
        max_quote_age: timedelta = timedelta(seconds=30),
    ) -> IndexPaperPosition:
        at = now or self.clock()
        quote_index = _quote_map(quotes)
        with self._lock:
            order = self.orders[proposal_id]
            if order.state is not PaperOrderState.AWAITING_QUOTES:
                raise ValueError("paper order is not awaiting quotes")
            prices = self._checked_prices(order.proposal, quote_index, at, max_quote_age)
            cashflow = sum(
                (-1 if leg.side is Side.BUY else 1) * price
                * leg.lot_size * order.proposal.lots
                for leg, _, price in prices
            )
            position = IndexPaperPosition(order.proposal, cashflow, at)
            order.state = PaperOrderState.FILLED
            order.entry_cashflow_inr = cashflow
            order.filled_at = at
            self.positions[proposal_id] = position
            try:
                self._persist_state()
            except Exception:
                self.positions.pop(proposal_id, None)
                order.state = PaperOrderState.AWAITING_QUOTES
                order.entry_cashflow_inr = None
                order.filled_at = None
                raise
            self.audit.record(
                "index_paper_fill", proposal_id, cashflow_inr=cashflow,
                lots=order.proposal.lots, fill_prices={
                    leg.contract_id: price for leg, _, price in prices
                },
            )
            return position

    def mark_to_market(
        self,
        proposal_id: str,
        quotes: Sequence[DerivativeQuote],
        *,
        now: datetime | None = None,
        max_quote_age: timedelta = timedelta(seconds=30),
    ) -> float:
        at = now or self.clock()
        quote_index = _quote_map(quotes)
        with self._lock:
            position = self.positions[proposal_id]
            prices = self._checked_prices(
                position.proposal, quote_index, at, max_quote_age, closing=True
            )
            exit_cashflow = sum(
                (1 if leg.side is Side.BUY else -1) * (
                    quote.bid if leg.side is Side.BUY else quote.ask
                ) * leg.lot_size * position.proposal.lots
                for leg, quote, _ in prices
            )
            costs = (
                position.proposal.fixed_round_trip_cost_inr
                + position.proposal.estimated_cost_per_lot_inr * position.proposal.lots
            )
            pnl = position.entry_cashflow_inr + exit_cashflow - costs
            if pnl <= -position.proposal.estimated_total_loss_inr:
                self._close_locked(proposal_id, pnl, "planned-risk-stop")
            return pnl

    def _close_locked(self, proposal_id: str, pnl: float, reason: str) -> float:
        position = self.positions.pop(proposal_id)
        order = self.orders[proposal_id]
        old_state = order.state
        old_realised = self.realised_pnl_inr
        order.state = PaperOrderState.CLOSED
        self.realised_pnl_inr += pnl
        try:
            self._persist_state()
        except Exception:
            self.positions[proposal_id] = position
            order.state = old_state
            self.realised_pnl_inr = old_realised
            raise
        self.audit.record(
            "index_paper_position_closed", proposal_id,
            reason=reason, net_pnl_inr=pnl,
        )
        return pnl

    def close(
        self,
        proposal_id: str,
        quotes: Sequence[DerivativeQuote],
        *,
        actor: str,
        now: datetime | None = None,
        max_quote_age: timedelta = timedelta(seconds=30),
    ) -> float:
        at = now or self.clock()
        quote_index = _quote_map(quotes)
        with self._lock:
            position = self.positions[proposal_id]
            prices = self._checked_prices(
                position.proposal, quote_index, at, max_quote_age, closing=True
            )
            exit_cashflow = sum(
                (1 if leg.side is Side.BUY else -1) * (
                    quote.bid if leg.side is Side.BUY else quote.ask
                ) * leg.lot_size * position.proposal.lots
                for leg, quote, _ in prices
            )
            costs = (
                position.proposal.fixed_round_trip_cost_inr
                + position.proposal.estimated_cost_per_lot_inr * position.proposal.lots
            )
            pnl = position.entry_cashflow_inr + exit_cashflow - costs
            return self._close_locked(proposal_id, pnl, actor)

    def kill(self, actor: str, reason: str) -> list[str]:
        with self._lock:
            old_killed = self._killed
            old_states = {key: order.state for key, order in self.orders.items()}
            self._killed = True
            cancelled = []
            for key, order in self.orders.items():
                if order.state is PaperOrderState.AWAITING_QUOTES:
                    order.state = PaperOrderState.CANCELLED
                    cancelled.append(key)
            try:
                self._persist_state()
            except Exception:
                self._killed = old_killed
                for key, state in old_states.items():
                    self.orders[key].state = state
                raise
            self.audit.record(
                "index_paper_kill", "global", actor,
                reason=reason, cancelled=cancelled,
            )
            return cancelled

    def resume(self, actor: str) -> None:
        with self._lock:
            old_killed = self._killed
            self._killed = False
            try:
                self._persist_state()
            except Exception:
                self._killed = old_killed
                raise
            self.audit.record("index_paper_resume", "global", actor)


def run_index_futures_backtest(
    bars: Sequence[Bar],
    family: StrategyFamily,
    costs,
    *,
    capital_inr: float = 2_000_000,
    lot_size: float = 1,
    trail_atr: float = 2.0,
):
    """Backtest an index-futures family with the shared event-driven engine.

    Option-spread families are deliberately excluded: their validation requires
    point-in-time option-chain quotes and contract replay, not underlying OHLCV.
    """
    from .backtest import BacktestConfig, run_backtest
    from .strategies import library

    factories = library()
    factory = factories.get(family.value)
    if factory is None:
        raise ValueError("this family needs option-chain replay or is unsupported")
    if capital_inr <= 0 or lot_size <= 0 or trail_atr <= 0:
        raise ValueError("capital, lot size and ATR trail must be positive")
    config = BacktestConfig(
        capital=capital_inr,
        costs=costs,
        lot_size=lot_size,
        trail_atr=trail_atr,
    )
    return run_backtest(bars, factory(), config)


def walk_forward_index_futures(
    bars: Sequence[Bar],
    family: StrategyFamily,
    grid: Sequence[dict],
    costs,
    *,
    capital_inr: float = 2_000_000,
    lot_size: float = 1,
    trail_atr: float = 2.0,
    train: int,
    test: int,
    min_trades: int = 10,
):
    """Chronological parameter selection on train windows, scoring unseen windows."""
    from .backtest import BacktestConfig, walk_forward
    from .strategies import library

    factory = library().get(family.value)
    if factory is None:
        raise ValueError("this family needs option-chain replay or is unsupported")
    if capital_inr <= 0 or lot_size <= 0 or trail_atr <= 0:
        raise ValueError("capital, lot size and ATR trail must be positive")
    config = BacktestConfig(
        capital=capital_inr,
        costs=costs,
        lot_size=lot_size,
        trail_atr=trail_atr,
    )
    return walk_forward(
        bars, factory, grid, config, train=train, test=test, min_trades=min_trades
    )
