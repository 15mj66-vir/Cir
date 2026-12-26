"""Option tools for the dashboard: strategy ideas from a market view, what-if
repricing, option-chain analytics and a basket risk preview.

All prices here are Black-Scholes *model* values unless the caller supplies
traded premiums. Probabilities are lognormal model estimates, not win rates.
Nothing in this module places orders.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal

from pydantic import Field, model_validator

from .contracts import Contract, Side
from .options import Leg, OptionKind, analyse_payoff, black_scholes, model_probability_of_profit

View = Literal["bullish", "bearish", "neutral", "volatile"]
TRADING_DAYS = 252
MAX_RISK_FRACTION = 0.005


def _years(days: float) -> float:
    return max(days, 1 / 375) / TRADING_DAYS


def _price(kind: OptionKind, spot: float, strike: float, days: float, iv: float, rate: float):
    return max(0.05, round(black_scholes(kind, spot, strike, _years(days), rate, iv).price, 2))


# (kind, side, strikes away from ATM: + is above spot) per template
_TEMPLATES: dict[View, dict[str, tuple[tuple[OptionKind, Side, int], ...]]] = {
    "bullish": {
        "Bull call spread": (("call", Side.BUY, 0), ("call", Side.SELL, 2)),
        "Bull put spread": (("put", Side.SELL, 0), ("put", Side.BUY, -2)),
        "Long call": (("call", Side.BUY, 0),),
    },
    "bearish": {
        "Bear put spread": (("put", Side.BUY, 0), ("put", Side.SELL, -2)),
        "Bear call spread": (("call", Side.SELL, 0), ("call", Side.BUY, 2)),
        "Long put": (("put", Side.BUY, 0),),
    },
    "neutral": {
        "Iron condor": (
            ("put", Side.BUY, -4),
            ("put", Side.SELL, -2),
            ("call", Side.SELL, 2),
            ("call", Side.BUY, 4),
        ),
        "Iron butterfly": (
            ("put", Side.BUY, -3),
            ("put", Side.SELL, 0),
            ("call", Side.SELL, 0),
            ("call", Side.BUY, 3),
        ),
    },
    "volatile": {
        "Long straddle": (("call", Side.BUY, 0), ("put", Side.BUY, 0)),
        "Long strangle": (("call", Side.BUY, 2), ("put", Side.BUY, -2)),
    },
}


class SuggestIn(Contract):
    view: View
    spot: float = Field(gt=0)
    strike_step: float = Field(gt=0)
    days_to_expiry: float = Field(gt=0, le=400)
    iv: float = Field(gt=0, le=3)
    lot_size: int = Field(gt=0)
    lots: int = Field(default=1, ge=1, le=50)
    rate: float = Field(default=0.065, ge=0, le=0.3)
    capital: float | None = Field(default=None, gt=0)


class StrategyIdea(Contract):
    name: str
    legs: tuple[Leg, ...]
    net_premium: float  # + received, - paid, in rupees for the whole position
    max_profit: float | None
    max_loss: float | None
    breakevens: tuple[float, ...]
    probability_of_profit: float
    reward_to_risk: float | None
    fits_risk_rule: bool | None


def suggest_strategies(req: SuggestIn) -> list[StrategyIdea]:
    atm = round(req.spot / req.strike_step) * req.strike_step
    units = req.lots * req.lot_size
    # Template offsets are in units of a quarter of the expected move to expiry, so
    # strikes widen for long expiries and volatile underlyings instead of hugging ATM.
    expected_move = req.spot * req.iv * _years(req.days_to_expiry) ** 0.5
    unit = max(1, round(0.25 * expected_move / req.strike_step))
    ideas = []
    for name, template in _TEMPLATES[req.view].items():
        legs = []
        for kind, side, away in template:
            strike = atm + away * unit * req.strike_step
            price = _price(kind, req.spot, strike, req.days_to_expiry, req.iv, req.rate)
            legs.append(Leg(kind=kind, side=side, price=price, strike=strike, units=units))
        payoff = analyse_payoff(legs)
        net = sum(leg.price * leg.units * (1 if leg.side is Side.SELL else -1) for leg in legs)
        pop = model_probability_of_profit(
            legs, req.spot, _years(req.days_to_expiry), req.rate, req.iv
        )
        reward = None
        if payoff.max_profit is not None and payoff.max_loss:
            reward = round(payoff.max_profit / -payoff.max_loss, 2)
        fits = None
        if req.capital is not None:
            limit = req.capital * MAX_RISK_FRACTION
            fits = payoff.max_loss is not None and -payoff.max_loss <= limit
        ideas.append(
            StrategyIdea(
                name=name,
                legs=tuple(legs),
                net_premium=round(net, 2),
                max_profit=None if payoff.max_profit is None else round(payoff.max_profit, 2),
                max_loss=None if payoff.max_loss is None else round(payoff.max_loss, 2),
                breakevens=tuple(round(b, 2) for b in payoff.breakevens),
                probability_of_profit=round(pop, 4),
                reward_to_risk=reward,
                fits_risk_rule=fits,
            )
        )
    # Defined-risk ideas first, then the higher model probability.
    return sorted(ideas, key=lambda i: (i.max_loss is None, -i.probability_of_profit))


class WhatIfIn(Contract):
    legs: tuple[Leg, ...] = Field(min_length=1, max_length=12)
    spot: float = Field(gt=0)
    days_to_expiry: float = Field(gt=0, le=400)
    iv: float = Field(gt=0, le=3)
    days_forward: float = Field(default=0, ge=0)
    iv_change: float = Field(default=0, ge=-2, le=2, description="Absolute, e.g. 0.02 = +2 points")
    spot_range_pct: float = Field(default=0.05, gt=0, le=0.5)
    points: int = Field(default=41, ge=5, le=201)
    rate: float = Field(default=0.065, ge=0, le=0.3)

    @model_validator(mode="after")
    def sane(self) -> WhatIfIn:
        if self.days_forward > self.days_to_expiry:
            raise ValueError("days_forward cannot pass expiry")
        if self.iv + self.iv_change <= 0:
            raise ValueError("volatility after the change must stay positive")
        return self


def _leg_value(leg: Leg, spot: float, days: float, iv: float, rate: float) -> float:
    if leg.kind == "future":
        return spot
    if days <= 0:
        return max(spot - leg.strike, 0) if leg.kind == "call" else max(leg.strike - spot, 0)
    return black_scholes(leg.kind, spot, leg.strike, _years(days), rate, iv).price


def _position_pnl(legs: Sequence[Leg], spot: float, days: float, iv: float, rate: float) -> float:
    total = 0.0
    for leg in legs:
        sign = 1 if leg.side is Side.BUY else -1
        total += sign * (_leg_value(leg, spot, days, iv, rate) - leg.price) * leg.units
    return total


def what_if(req: WhatIfIn) -> dict[str, object]:
    left = req.days_to_expiry - req.days_forward
    iv = req.iv + req.iv_change
    low, high = req.spot * (1 - req.spot_range_pct), req.spot * (1 + req.spot_range_pct)
    step = (high - low) / (req.points - 1)
    curve = []
    for i in range(req.points):
        s = low + i * step
        curve.append(
            {
                "spot": round(s, 2),
                "pnl_on_date": round(_position_pnl(req.legs, s, left, iv, req.rate), 2),
                "pnl_at_expiry": round(_position_pnl(req.legs, s, 0, iv, req.rate), 2),
            }
        )
    greeks = {"delta": 0.0, "gamma": 0.0, "theta": 0.0, "vega": 0.0}
    for leg in req.legs:
        sign = 1 if leg.side is Side.BUY else -1
        if leg.kind == "future":
            greeks["delta"] += sign * leg.units
            continue
        g = black_scholes(leg.kind, req.spot, leg.strike, _years(left), req.rate, iv)
        for name in greeks:
            greeks[name] += sign * getattr(g, name) * leg.units
    return {
        "pnl_now": round(_position_pnl(req.legs, req.spot, left, iv, req.rate), 2),
        "curve": curve,
        "greeks": {k: round(v, 4) for k, v in greeks.items()},
        "basis": "Black-Scholes model; theta per calendar day, vega per 1 IV point",
    }


class ChainRow(Contract):
    strike: float = Field(gt=0)
    call_oi: float = Field(default=0, ge=0)
    put_oi: float = Field(default=0, ge=0)
    call_oi_change: float = 0
    put_oi_change: float = 0
    call_ltp_change: float = 0
    put_ltp_change: float = 0
    call_volume: float = Field(default=0, ge=0)
    put_volume: float = Field(default=0, ge=0)
    call_iv: float | None = Field(default=None, gt=0)
    put_iv: float | None = Field(default=None, gt=0)


class ChainIn(Contract):
    spot: float = Field(gt=0)
    rows: tuple[ChainRow, ...] = Field(min_length=1, max_length=400)


def buildup(price_change: float, oi_change: float) -> str:
    """Standard reading of price and open-interest change together."""
    if oi_change == 0:
        return "no_change"
    labels = (
        ("long_buildup", "short_buildup", "oi_added")
        if oi_change > 0
        else ("short_covering", "long_unwinding", "oi_cut")
    )
    return labels[0] if price_change > 0 else labels[1] if price_change < 0 else labels[2]


def chain_analytics(req: ChainIn) -> dict[str, object]:
    rows = sorted(req.rows, key=lambda r: r.strike)
    call_oi = sum(r.call_oi for r in rows)
    put_oi = sum(r.put_oi for r in rows)
    call_vol = sum(r.call_volume for r in rows)
    put_vol = sum(r.put_volume for r in rows)

    def writers_pain(expiry: float) -> float:
        return sum(
            max(expiry - r.strike, 0) * r.call_oi + max(r.strike - expiry, 0) * r.put_oi
            for r in rows
        )

    max_pain = min(rows, key=lambda r: (writers_pain(r.strike), abs(r.strike - req.spot))).strike
    atm = min(rows, key=lambda r: abs(r.strike - req.spot))
    skew = None
    if atm.call_iv is not None and atm.put_iv is not None:
        skew = round(atm.put_iv - atm.call_iv, 4)
    return {
        "pcr_oi": round(put_oi / call_oi, 3) if call_oi else None,
        "pcr_volume": round(put_vol / call_vol, 3) if call_vol else None,
        "max_pain": max_pain,
        "resistance": max(rows, key=lambda r: r.call_oi).strike if call_oi else None,
        "support": max(rows, key=lambda r: r.put_oi).strike if put_oi else None,
        "atm_strike": atm.strike,
        "atm_iv_skew": skew,
        "buildup": [
            {
                "strike": r.strike,
                "call": buildup(r.call_ltp_change, r.call_oi_change),
                "put": buildup(r.put_ltp_change, r.put_oi_change),
            }
            for r in rows
        ],
        "note": "PCR, max pain and OI levels describe positioning; they are not forecasts.",
    }


class BasketIn(Contract):
    legs: tuple[Leg, ...] = Field(min_length=1, max_length=12)
    capital: float = Field(gt=0)
    cost_per_order: float = Field(default=20, ge=0)


def basket_preview(req: BasketIn) -> dict[str, object]:
    """Whole-basket check before one Yes/No; costs cover entry and exit orders."""
    costs = req.cost_per_order * 2 * len(req.legs)
    payoff = analyse_payoff(req.legs, costs)
    net = sum(leg.price * leg.units * (1 if leg.side is Side.SELL else -1) for leg in req.legs)
    limit = req.capital * MAX_RISK_FRACTION
    if payoff.max_loss is None:
        allowed, reason = False, "loss is unlimited: add a hedge leg to cap it"
    elif -payoff.max_loss > limit:
        allowed, reason = False, f"worst case ₹{-payoff.max_loss:,.0f} exceeds ₹{limit:,.0f} (0.5%)"
    else:
        allowed, reason = True, "worst case is within 0.5% of capital"
    return {
        "net_premium": round(net, 2),
        "estimated_costs": round(costs, 2),
        "max_profit": None if payoff.max_profit is None else round(payoff.max_profit, 2),
        "max_loss": None if payoff.max_loss is None else round(payoff.max_loss, 2),
        "breakevens": [round(b, 2) for b in payoff.breakevens],
        "risk_limit": round(limit, 2),
        "allowed": allowed,
        "reason": reason,
        "margin_note": "Exchange margin (SPAN + exposure) comes from the broker, not from here.",
    }
