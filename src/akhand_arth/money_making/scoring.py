"""T-644 Strategy Composite Score (0-100) and the selection gate.

S = 0.20 PF + 0.15 WR + 0.20 E + 0.15 R + 0.10 ST + 0.10 DD + 0.10 RC, each part scaled 0-100.
The weights are the blueprint's starting guess, not a proven formula; the gate below, not the
score, decides whether a strategy may trade.
"""

from __future__ import annotations

WEIGHTS = {"PF": 0.20, "WR": 0.15, "E": 0.20, "R": 0.15, "ST": 0.10, "DD": 0.10, "RC": 0.10}

# A strategy may be selected only if its in-sample record passes every line here.
GATE = {"min_trades": 40, "min_expectancy_r": 0.05, "min_profit_factor": 1.10, "min_t_stat": 2.0}


def _clip(x: float | None) -> float:
    if x is None or x != x:
        return 0.0
    return max(0.0, min(100.0, x))


def parts(m: dict, regime_expectancy: float | None = None) -> dict[str, float]:
    if not m.get("trades"):
        return dict.fromkeys(WEIGHTS, 0.0)
    pf = m.get("profit_factor")
    payoff = m.get("payoff_ratio")
    trades = m["trades"]
    dd_per_trade = m.get("max_drawdown_r", 0.0) / max(trades, 1) ** 0.5
    rc = regime_expectancy if regime_expectancy is not None else m.get("expectancy_r")
    return {
        "PF": _clip(((pf or 0) - 1) * 100),  # PF 2.0 -> 100
        "WR": _clip((m["win_rate"] - 0.25) / 0.35 * 100),  # 25% -> 0, 60% -> 100
        "E": _clip(m["expectancy_r"] / 0.5 * 100),  # +0.5R a trade -> 100
        "R": _clip(((payoff or 0) - 1) / 2 * 100),  # payoff 3 -> 100
        "ST": _clip(m.get("years_positive", 0) * 100),
        "DD": _clip(100 - dd_per_trade * 25),  # drawdown scaled by sqrt(trades)
        "RC": _clip((rc or 0) / 0.5 * 100),
    }


def composite_score(m: dict, regime_expectancy: float | None = None) -> float:
    p = parts(m, regime_expectancy)
    return round(sum(WEIGHTS[k] * p[k] for k in WEIGHTS), 1)


def passes_gate(m: dict) -> tuple[bool, list[str]]:
    why = []
    if m.get("trades", 0) < GATE["min_trades"]:
        why.append(f"trades {m.get('trades', 0)} < {GATE['min_trades']}")
        return False, why
    if (m.get("expectancy_r") or 0) < GATE["min_expectancy_r"]:
        why.append("expectancy too low")
    if (m.get("profit_factor") or 0) < GATE["min_profit_factor"]:
        why.append("profit factor too low")
    if (m.get("t_stat") or 0) < GATE["min_t_stat"]:
        why.append("not statistically distinguishable from luck (t < 2)")
    return not why, why
