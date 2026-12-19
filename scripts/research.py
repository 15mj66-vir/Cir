"""Eight hypotheses, written down before any was run, each tested once by walk-forward.

With eight ideas on two indices, one lucky |t| above 2 is likely, so the bar is Bonferroni:
one-sided p below 0.05/16, which is t above about 2.73. Same data and costs as
real_data_backtest.py. Run: python scripts/research.py DATA OUT.json
"""
from __future__ import annotations

import json
import sys
from functools import partial
from pathlib import Path

from real_data_backtest import CAPITAL, COSTS, GRID, daily, random_entries

from akhand_arth.backtest import BacktestConfig, walk_forward
from akhand_arth.builder import StrategySpec, build


def o(field: str, agg: str = "last", length: int = 1, offset: int = 0, multiply: float = 1) -> dict:
    return {"field": field, "agg": agg, "length": length, "offset": offset, "multiply": multiply}


def c(left: dict, op: str, right: dict) -> dict:
    return {"left": left, "op": op, "right": right}


CLOSE, OPEN = o("close"), o("open")
MEAN = partial(o, "close", "mean")
UP = c(CLOSE, ">", MEAN(200))
DOWN = c(CLOSE, "<", MEAN(200))

HYPOTHESES = {
    "200-day trend, long only": {"long": [UP, c(MEAN(50), ">", MEAN(200))]},
    "12-month momentum, both sides": {
        "long": [c(CLOSE, ">", o("close", offset=250))],
        "short": [c(CLOSE, "<", o("close", offset=250))],
    },
    "55-day breakout, both sides": {
        "long": [c(CLOSE, ">", o("high", "max", 55, 1))],
        "short": [c(CLOSE, "<", o("low", "min", 55, 1))],
    },
    "55-day breakout in uptrend, long only": {
        "long": [c(CLOSE, ">", o("high", "max", 55, 1)), UP]
    },
    "5-day low dip in uptrend, long only": {
        "long": [c(CLOSE, "<", o("low", "min", 5, 1)), UP]
    },
    "3 falling closes in uptrend, long only": {
        "long": [
            c(CLOSE, "<", o("close", offset=1)),
            c(o("close", offset=1), "<", o("close", offset=2)),
            c(o("close", offset=2), "<", o("close", offset=3)),
            UP,
        ]
    },
    "Gap-down recovery in uptrend, long only": {
        "long": [c(OPEN, "<", o("low", offset=1)), c(CLOSE, ">", o("close", offset=1)), UP]
    },
    "Bounce failure in downtrend, short only": {
        "short": [c(o("high", "max", 5), ">", MEAN(20)), c(CLOSE, "<", o("low", offset=1)), DOWN]
    },
}
NEEDED_T = 2.73


def main(root: Path, out: Path) -> None:
    rows = []
    for index in ("Nifty 50", "Bank Nifty"):
        bars = daily(root, index)
        config = BacktestConfig(capital=CAPITAL, costs=COSTS)
        for name, rules in HYPOTHESES.items():
            spec = StrategySpec.model_validate({"name": name, "version": "1", **rules})
            result, _ = walk_forward(bars, partial(build, spec), GRID, config, 750, 250)
            s = result.summary()
            row = {"index": index, "hypothesis": name, **s}
            if s["trades"] >= 30:
                side = {"long": "buy", "short": "sell"}
                sides = [side[k] for k in rules]
                base = random_entries(bars, config, s["trades"], 750, sides=sides)
                row["random_mean_r"] = sum(base) / len(base)
                row["beats_random_pct"] = 100 * sum(x < s["expectancy_r"] for x in base) / len(base)
            row["passes"] = bool(s["trades"] >= 30 and (s["t_stat"] or 0) > NEEDED_T)
            rows.append(row)
            print(json.dumps(row), flush=True)
    report = {"needed_t": NEEDED_T, "costs": COSTS.source, "tests": rows}
    out.write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
