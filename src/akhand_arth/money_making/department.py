"""Department 21 entry point: today's regime, today's candidates, and the Risk Guardian's answer.

Output is a list of advisory proposals for the paper account. Each still needs the existing
risk gate and the human Yes/No approval (approval_gate.py). Nothing here can place an order.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

from ..contracts import RiskRequest, Side
from ..costs import CostSchedule
from ..risk import evaluate_risk
from .engine import GuardianLimits
from .features import Series
from .library import StrategyDef
from .regimes import market_trend, volatility_at
from .selector import Selection


@dataclass
class Proposal:
    symbol: str
    strategy: str
    department: str
    side: str
    signal_date: str
    reference_price: float
    stop: float
    quantity: int
    planned_loss: float
    t644_score: float
    regime: str
    note: str = "advisory; paper only; needs risk gate and your Yes/No"


def today(
    universe: Sequence[Series],
    strategies: Sequence[StrategyDef],
    market: Series,
    selection: Selection,
    costs: CostSchedule,
    limits: GuardianLimits | None = None,
) -> dict:
    limits = limits or GuardianLimits()
    last = max(s.dates[-1] for s in universe)
    trend = market_trend(market, last)
    mi = market.index_on_or_before(last)
    vol = volatility_at(market, mi) if mi is not None else None
    out: list[Proposal] = []
    for st in strategies:
        if not selection.allows(st.name, str(trend) if trend else None):
            continue
        for s in universe:
            i = len(s) - 1
            if s.dates[i] != last:
                continue
            try:
                hit = st.rule(s, i)
            except (IndexError, ZeroDivisionError):
                hit = False
            if not hit:
                continue
            a = s.ind["atr"][i]
            ref = s.close[i]
            stop = ref - st.sign * st.stop_atr * a
            dec = evaluate_risk(
                RiskRequest(
                    capital=limits.capital,
                    risk_fraction=limits.risk_fraction,
                    entry_price=ref,
                    stop_price=stop,
                    side=Side.BUY if st.sign > 0 else Side.SELL,
                    estimated_round_trip_cost=costs.fixed_round_trip,
                    estimated_cost_per_unit=costs.planned_per_unit(ref, stop),
                )
            )
            if not dec.allowed:
                continue
            qty = min(
                dec.quantity, int(limits.max_position_notional_fraction * limits.capital / ref)
            )
            out.append(
                Proposal(
                    s.symbol,
                    st.name,
                    st.department,
                    st.side,
                    str(last),
                    round(ref, 2),
                    round(stop, 2),
                    qty,
                    round(dec.estimated_loss * qty / max(dec.quantity, 1), 2),
                    selection.active[st.name],
                    str(trend),
                )
            )
    out.sort(key=lambda p: -p.t644_score)
    decision = "TRADE" if out else "NO TRADE"
    return {
        "as_of": str(last),
        "market_trend": str(trend),
        "market_volatility": str(vol),
        "active_strategies": {
            k: v for k, v in sorted(selection.active.items(), key=lambda x: -x[1])
        },
        "decision": decision,
        "proposals": [asdict(p) for p in out[: limits.max_positions]],
    }
