"""Full validation of the Money Making department on real NSE daily data.

Data (not stored here): github.com/BennyThadikaran/eod2_data, folder daily/ (NSE bhavcopy,
split and bonus adjusted). Universe: the 50 current Nifty 50 stocks; market proxy NIFTYBEES.
Run: python scripts/money_making_backtest.py EOD2_DAILY_DIR OUT_DIR

Steps: every strategy alone (in-sample 2010-2018, out-of-sample 2019-2026), Monte Carlo,
random-entry check, cost stress, parameter sensitivity; T-644 score and gate on in-sample only;
then the whole department on one Rs 20 lakh paper account, out-of-sample only.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from datetime import date
from pathlib import Path

from akhand_arth.costs import CostSchedule
from akhand_arth.money_making.department import today
from akhand_arth.money_making.engine import GuardianLimits, portfolio, signals, standalone
from akhand_arth.money_making.features import build_series
from akhand_arth.money_making.library import NOT_TESTABLE, build_library
from akhand_arth.money_making.regimes import market_trend
from akhand_arth.money_making.scoring import composite_score, parts, passes_gate
from akhand_arth.money_making.selector import select
from akhand_arth.money_making.validation import (
    by_regime,
    equity_metrics,
    monte_carlo,
    random_benchmark,
    trade_metrics,
)

NIFTY50 = (
    "adanient adaniports apollohosp asianpaint axisbank bajaj-auto bajfinance bajajfinsv bel "
    "bhartiartl cipla coalindia drreddy eichermot eternal grasim hcltech hdfcbank hdfclife "
    "hindalco hindunilvr icicibank indigo infy itc jiofin jswsteel kotakbank lt m&m maruti "
    "maxhealth nestleind ntpc ongc powergrid reliance sbilife sbin shriramfin sunpharma "
    "tataconsum tmpv tatasteel tcs techm titan trent ultracemco wipro"
).split()
CAPITAL = 2_000_000
START, SPLIT, END = date(2010, 1, 1), date(2019, 1, 1), date(2026, 12, 18)
# Stock futures, 2026 rates (STT 0.05% sell from 1 Apr 2026, stamp 0.002% buy, NSE + SEBI,
# GST 18%, Rs 20 an order). Slippage 0.05% a side is an assumption for Nifty 50 stocks.
COSTS = CostSchedule(
    source="NSE stock futures 2026 rates; slippage 0.05% a side assumed",
    as_of=date(2026, 12, 21),
    brokerage_per_order=20,
    buy_tax_rate=0.00002,
    sell_tax_rate=0.0005,
    exchange_rate=0.0000193,
    gst_rate=0.18,
    slippage_rate=0.0005,
)
STRESS = COSTS.model_copy(update={"slippage_rate": 0.0015, "source": "3x slippage stress"})


def r4(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: r4(v) for k, v in x.items()}
    if isinstance(x, list):
        return [r4(v) for v in x]
    return x


def main(data: Path, out: Path) -> None:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    universe = []
    for sym in NIFTY50:
        universe += build_series(data / f"{sym}.csv", sym.upper(), date(2008, 1, 1))
    market = build_series(data / "niftybees.csv", "NIFTYBEES", date(2007, 1, 1))[0]
    umap = {s.symbol: s for s in universe}
    lib = build_library(market)
    cache = {(s.symbol, st.name): signals(s, st) for s in universe for st in lib}
    print(f"loaded {len(universe)} series, {len(lib)} strategies in {time.time() - t0:.0f}s")

    def regime(d):
        t = market_trend(market, d)
        return str(t) if t else None

    report: dict = {
        "universe": [s.symbol for s in universe],
        "costs": COSTS.source,
        "periods": {
            "in_sample": [str(START), "2018-12-31"],
            "out_of_sample": [str(SPLIT), str(END)],
        },
        "not_testable": NOT_TESTABLE,
        "strategies": {},
    }
    trades_all = {}
    for st in lib:
        tr = standalone(universe, st, COSTS, CAPITAL, START, END, cache)
        trades_all[st.name] = tr
        ins = [t for t in tr if t.entry_date < SPLIT]
        oos = [t for t in tr if t.entry_date >= SPLIT]
        mi, mo = trade_metrics(ins), trade_metrics(oos)
        gate_ok, gate_why = passes_gate(mi)
        stress = trade_metrics(
            [t for t in standalone(universe, st, STRESS, CAPITAL, SPLIT, END, cache)]
        )
        sens = {}
        for k in (-1.0, 1.0):
            alt = replace(st, trail_atr=st.trail_atr + k, stop_atr=st.stop_atr + k / 2)
            m = trade_metrics(
                standalone(
                    universe,
                    alt,
                    COSTS,
                    CAPITAL,
                    SPLIT,
                    END,
                    cache={(s.symbol, alt.name): cache[(s.symbol, st.name)] for s in universe},
                )
            )
            sens[f"trail{st.trail_atr + k:g}_stop{st.stop_atr + k / 2:g}"] = m.get("expectancy_r")
        report["strategies"][st.name] = {
            "department": st.department,
            "side": st.side,
            "rule": st.description,
            "in_sample": mi,
            "out_of_sample": mo,
            "t644_in_sample": composite_score(mi) if mi.get("trades") else None,
            "t644_parts_in_sample": parts(mi),
            "t644_out_of_sample": composite_score(mo) if mo.get("trades") else None,
            "gate_in_sample": {"passes": gate_ok, "why": gate_why},
            "regimes_in_sample": by_regime(ins, regime),
            "regimes_out_of_sample": by_regime(oos, regime),
            "monte_carlo_oos": monte_carlo([t.r for t in oos]),
            "random_entry_oos": random_benchmark(oos, umap, st, COSTS, CAPITAL),
            "oos_expectancy_3x_slippage": stress.get("expectancy_r"),
            "oos_param_sensitivity": sens,
        }
        print(
            f"{st.name:26s} IS {mi.get('trades', 0):5d} {mi.get('expectancy_r', 0):+.3f}R  "
            f"OOS {mo.get('trades', 0):5d} {mo.get('expectancy_r', 0):+.3f}R  "
            f"gate={gate_ok}  {time.time() - t0:.0f}s"
        )

    limits = GuardianLimits(capital=CAPITAL)
    fixed = select(trades_all, SPLIT, regime)
    report["selection_fixed"] = {
        "active": fixed.active,
        "regimes": {k: sorted(v) for k, v in fixed.regimes.items()},
        "rejected": fixed.rejected,
    }
    yearly = {y: select(trades_all, date(y, 1, 1), regime) for y in range(2019, 2027)}
    report["selection_walk_forward"] = {
        str(y): {"active": s.active, "regimes": {k: sorted(v) for k, v in s.regimes.items()}}
        for y, s in yearly.items()
    }

    runs = {
        "A_fixed_selection": (lambda st, d: fixed.allows(st.name, regime(d)), fixed.active),
        "B_walk_forward_yearly": (
            lambda st, d: yearly[d.year].allows(st.name, regime(d)),
            {k: v for s in yearly.values() for k, v in s.active.items()},
        ),
        "C_all_strategies_no_filter": (lambda st, d: True, {}),
    }
    report["portfolio"] = {}
    for name, (allow, prio) in runs.items():
        res = portfolio(universe, lib, COSTS, limits, SPLIT, END, allow, prio, cache)
        report["portfolio"][name] = {
            "equity": equity_metrics(res.equity, CAPITAL),
            "trades": trade_metrics(res.trades),
            "monte_carlo": monte_carlo([t.r for t in res.trades]),
            "blocked_days_daily_loss": res.blocked_days,
            "skipped": res.skipped,
            "by_strategy": {
                k: trade_metrics([t for t in res.trades if t.strategy == k])
                for k in sorted({t.strategy for t in res.trades})
            },
        }
        if name.startswith("B"):
            Path(out / "equity_B.csv").write_text(
                "date,equity\n" + "".join(f"{d},{v:.0f}\n" for d, v in res.equity)
            )
            Path(out / "trades_B.csv").write_text(
                "symbol,strategy,side,entry_date,exit_date,entry,exit,units,net_pnl,r,reason\n"
                + "".join(
                    f"{t.symbol},{t.strategy},{t.side},{t.entry_date},{t.exit_date},"
                    f"{t.entry:.2f},{t.exit:.2f},{t.units:.0f},{t.net_pnl:.0f},{t.r:.3f},"
                    f"{t.reason}\n"
                    for t in res.trades
                )
            )
        e = report["portfolio"][name]["equity"]
        print(
            f"{name}: CAGR {e.get('cagr')} maxDD {e.get('max_drawdown_pct')} "
            f"trades {len(res.trades)} {time.time() - t0:.0f}s"
        )

    i0, i1 = market.index_on_or_before(SPLIT), market.index_on_or_before(END)
    bh = [
        (market.dates[k], CAPITAL * market.close[k] / market.open[i0 + 1])
        for k in range(i0 + 1, i1 + 1)
    ]
    report["benchmark_niftybees_buy_hold"] = equity_metrics(bh, CAPITAL)
    report["today"] = today(universe, lib, market, yearly[2026], COSTS, limits)
    report["runtime_seconds"] = round(time.time() - t0)
    (out / "money_making_backtest.json").write_text(
        json.dumps(r4(report), indent=1, ensure_ascii=False, default=str)
    )
    print("done", report["runtime_seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
