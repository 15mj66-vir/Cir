"""Backtest the intraday Nifty option strategies on real one-minute option prices.

Data (not stored here, CC BY-NC 4.0, personal research only):
huggingface.co/datasets/thetrademarkk/india-index-options-1m - put index/NIFTY.parquet at
DATA_DIR/index.parquet and options/NIFTY/<expiry>.parquet at DATA_DIR/<expiry>.parquet.
In-sample to 31 Dec 2023, out-of-sample from 1 Jan 2024. Needs pandas and pyarrow.
Run: python scripts/intraday_options_backtest.py DATA_DIR CACHE_DIR OUT_JSON
"""

from __future__ import annotations

import json
import os
import pickle
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path
from random import Random
from statistics import fmean

from akhand_arth.costs import CostSchedule
from akhand_arth.money_making import intraday_options as io
from akhand_arth.money_making.scoring import composite_score, passes_gate
from akhand_arth.money_making.validation import monte_carlo, trade_metrics

SPLIT = date(2024, 1, 1)
COSTS = CostSchedule(
    source="NSE index options, rates since 1 Apr 2026 applied to every year: STT 0.15% of sell "
    "premium, stamp 0.003% buy, NSE + SEBI 0.03563% a side, GST 18%, Rs 20 an order",
    as_of=date(2026, 12, 21),
    brokerage_per_order=20,
    buy_tax_rate=0.00003,
    sell_tax_rate=0.0015,
    exchange_rate=0.0003563,
    gst_rate=0.18,
    slippage_rate=0,  # charged in rupees by Fills
)


def _minutes(frame):
    ts = frame["timestamp"].dt
    return ts.hour * 60 + ts.minute - 555


def convert(args) -> tuple[str, list[str]]:
    """One expiry file -> pickled Day objects for the days on which it is the nearest expiry."""
    import numpy as np
    import pandas as pd

    root, cache, prev, exp = args
    target = Path(cache) / f"{exp}.pkl"
    if target.exists():
        return exp, pickle.loads(target.read_bytes())[1]
    spot = pd.read_parquet(Path(root) / "index.parquet")
    spot = spot[(spot.trading_day > prev) & (spot.trading_day <= exp)]
    opt = pd.read_parquet(Path(root) / f"{exp}.parquet")
    opt = opt[(opt.trading_day > prev) & (opt.trading_day <= exp)]
    days, skipped = [], []
    for day, s in spot.groupby("trading_day"):
        s = s.assign(m=_minutes(s)).query("0 <= m < 375").drop_duplicates("m").set_index("m")
        q = opt[opt.trading_day == day]
        if len(s) < 370 or q.empty:
            skipped.append(f"{day}: {len(s)} index minutes, {len(q)} option rows")
            continue
        s = s.reindex(range(375))
        close = s.close.ffill().bfill()
        cols = [s[c].fillna(close).tolist() for c in ("open", "high", "low")]
        q = q[(q.strike > min(cols[2]) - 700) & (q.strike < max(cols[1]) + 700)]
        q = q.assign(m=_minutes(q)).query("0 <= m < 375")
        d = io.Day(date.fromisoformat(day), date.fromisoformat(exp), *cols, close.tolist())
        for (strike, kind), g in q.groupby(["strike", "option_type"]):
            idx = g.m.to_numpy()
            arr = []
            for c in ("open", "high", "low", "close", "volume", "open_interest"):
                a = np.full(375, np.nan)
                a[idx] = g[c].to_numpy(dtype=float)
                arr.append(a.tolist())
            d.options[(int(strike), kind[0])] = io.OptionBars(*arr)
        days.append(d)
    target.write_bytes(pickle.dumps((days, skipped), protocol=5))
    return exp, skipped


def shuffled(contexts, st: io.BuyDef, trades, f: io.Fills, runs: int = 10) -> dict:
    """Same days, same exits, random direction and entry time inside the strategy's window."""
    by_day = {x.d.day: x for x in contexts}
    rng, means = Random(5), []
    lo, hi = max((st.first + 1) // io.BAR - 1, 1), (st.last + 1) // io.BAR - 1

    def one(x):
        return io.walk_buy(x, st, rng.randint(lo, hi), rng.choice((1, -1)), f)

    for _ in range(runs):
        rs = [r.r for t in trades if (r := one(by_day[t.entry_date]))]
        means.append(fmean(rs))
    actual = fmean(t.r for t in trades)
    beats = 100 * sum(actual > m for m in means) / runs
    return {"random_mean_r": fmean(means), "beats_random_pct": beats}


_CTX: list[io.Context] = []


def evaluate(name: str) -> tuple[str, dict]:
    st = next(s for s in io.ALL if s.name == name)
    f, stress = io.Fills(COSTS), io.Fills(COSTS, multiple=2)
    zero = dict.fromkeys(
        ("brokerage_per_order", "buy_tax_rate", "sell_tax_rate", "exchange_rate"), 0
    )
    free = io.Fills(COSTS.model_copy(update=zero), multiple=0)
    trades = io.run(_CTX, st, f)
    ins = [t for t in trades if t.entry_date < SPLIT]
    oos = [t for t in trades if t.entry_date >= SPLIT]
    mi, mo = trade_metrics(ins), trade_metrics(oos)
    sm = trade_metrics([t for t in io.run(_CTX, st, stress) if t.entry_date >= SPLIT])
    fm = trade_metrics([t for t in io.run(_CTX, st, free) if t.entry_date >= SPLIT])
    ok_i, why_i = passes_gate(mi)
    ok_o, why_o = passes_gate(mo)
    ok_s = (sm.get("expectancy_r") or 0) > 0
    rnd = shuffled(_CTX, st, oos, f) if isinstance(st, io.BuyDef) and oos else None
    return name, {
        "group": st.group,
        "rule": (st.rule.__doc__ if isinstance(st, io.BuyDef) else None),
        "passed": ok_i and ok_o and ok_s,
        "why_not": [f"2021-23: {w}" for w in why_i]
        + [f"2024-26: {w}" for w in why_o]
        + ([] if ok_s else ["loses with double slippage"]),
        "score_t644": composite_score(mi),
        "in_sample": mi,
        "out_of_sample": mo,
        "oos_double_slippage_r": sm.get("expectancy_r"),
        "oos_before_costs_r": fm.get("expectancy_r"),
        "monte_carlo_oos": monte_carlo([t.r for t in oos], 500),
        "random_entry_oos": rnd,
        "exits": {w: sum(t.reason == w for t in oos) for w in sorted({t.reason for t in oos})},
        "worst_trade_r": min((t.r for t in trades), default=None),
    }


def main(root: Path, cache: Path, out: Path) -> None:
    cache.mkdir(parents=True, exist_ok=True)
    exps = sorted(p.stem for p in root.glob("20*.parquet"))
    jobs = [(root, cache, a, b) for a, b in zip(["2000-01-01", *exps], exps, strict=False)]
    workers = os.cpu_count() or 2
    skipped: list[str] = []
    with ProcessPoolExecutor(workers) as pool:
        for _, s in pool.map(convert, jobs):
            skipped += s
    days = [d for e in exps for d in pickle.loads((cache / f"{e}.pkl").read_bytes())[0]]
    _CTX.extend(io.build_contexts(days))
    with ProcessPoolExecutor(min(workers, 4)) as pool:  # forked: shares _CTX
        res = dict(pool.map(evaluate, [s.name for s in io.ALL]))
    gamma = [n for n, r in res.items() if r["group"] == "Gamma Blast"]
    pick = max(gamma, key=lambda n: res[n]["in_sample"].get("expectancy_r", -9))
    report = {
        "days": [str(_CTX[0].d.day), str(_CTX[-1].d.day), len(_CTX)],
        "expiry_days": sum(x.d.is_expiry for x in _CTX),
        "split": str(SPLIT),
        "skipped_days": skipped,
        "costs": COSTS.source + "; slippage max(Rs 0.15, 0.3% of premium) a side, assumed",
        "lot": 65,
        "gamma_pick_in_sample": pick,
        "strategies": res,
    }
    out.write_text(json.dumps(report, indent=1, default=str))
    print(report["days"], "expiry", report["expiry_days"], "skipped", len(skipped), pick)
    for n, r in res.items():
        line = [f"{n:26}", "PASS" if r["passed"] else "fail"]
        for m in (r["in_sample"], r["out_of_sample"]):
            if m["trades"]:
                line.append(
                    f"| n {m['trades']} win {m['win_rate']:.2f} E {m['expectancy_r']:+.3f} "
                    f"pf {m['profit_factor'] or 0:.2f} t {m['t_stat'] or 0:+.1f}"
                )
        print(*line)


if __name__ == "__main__":
    main(*(Path(a) for a in sys.argv[1:4]))
