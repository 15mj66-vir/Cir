"""Validate the two scanners: record highs a week ahead, and graded trades at 1:2 to 1:10.

Data: github.com/BennyThadikaran/eod2_data, folder daily/. Learn on 2013-2018 (stocks 2010-2018),
judge on 2019 onwards. Run: python scripts/scanner_backtest.py EOD2_DAILY_DIR OUT_DIR
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import replace
from datetime import date
from multiprocessing import Pool
from pathlib import Path
from random import Random
from statistics import fmean, median, stdev

from akhand_arth.costs import CostSchedule
from akhand_arth.money_making.ath_scanner import (
    FRESH_BARS,
    HORIZON,
    WARMUP,
    HitModel,
    cell,
    first_high_rule,
    is_fresh,
    near_high_rule,
    reached,
    with_sector,
)
from akhand_arth.money_making.engine import GuardianLimits, portfolio, signals, standalone
from akhand_arth.money_making.library import StrategyDef, build_library
from akhand_arth.money_making.scanner_run import graded_days, load, signal_days, tables
from akhand_arth.money_making.scoring import passes_gate
from akhand_arth.money_making.trade_scanner import (
    MIN_TURNOVER,
    REWARDS,
    SIGNAL,
    SIGNAL_REWARD,
    SIGNAL_STOP_ATR,
    STOP_ATR,
    grade_rule,
)
from akhand_arth.money_making.validation import equity_metrics, random_benchmark, trade_metrics

ROOT = Path(__file__).resolve().parents[1]
SPLIT, END = date(2019, 1, 1), date(2026, 12, 23)
SECTOR_START, STOCK_START, TRADE_START = date(2013, 1, 1), date(2010, 1, 1), date(2013, 3, 1)
CAPITAL, THRESHOLD = 2_000_000, 0.5
COSTS = CostSchedule(  # same assumptions as money_making_backtest.py
    source="NSE stock futures 2026 rates; slippage 0.05% a side assumed",
    as_of=date(2026, 12, 21), brokerage_per_order=20, buy_tax_rate=0.00002,
    sell_tax_rate=0.0005, exchange_rate=0.0000193, gst_rate=0.18, slippage_rate=0.0005,
)
STRESS = COSTS.model_copy(update={"slippage_rate": 0.0015, "source": "3x slippage stress"})
# name: stop ATR, trail ATR (999 = no trailing), maximum bars held, target in R
EXITS = {
    "1to2_week": (1.0, 999.0, 5, 2.0),
    "1to2_two_weeks": (1.5, 999.0, 10, 2.0),
    "atr_trail": (2.5, 3.0, 40, None),
}


def correlation(a, b, bars=750) -> float | None:
    ib = {d: k for k, d in enumerate(b.dates)}
    xs, ys = [], []
    for i in range(max(1, len(a) - bars), len(a)):
        j = ib.get(a.dates[i])
        if j:
            xs.append(a.close[i] / a.close[i - 1] - 1)
            ys.append(b.close[j] / b.close[j - 1] - 1)
    if len(xs) < 60:
        return None
    mx, my = fmean(xs), fmean(ys)
    sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True))
    return sxy / (sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys)) ** 0.5


def judge(series, model, market, start, end) -> dict:
    """Out-of-sample honesty check of the odds, and what happened after an alert."""
    ps, base, dist, ys, bins = [], [], [], [], {}
    alert, everyday = [], {}
    events, seen = 0, dict.fromkeys((0.3, 0.4, 0.5), 0)
    for s in series:
        for i in range(WARMUP, len(s) - HORIZON):
            if not start <= s.dates[i] <= end:
                continue
            c = cell(s, i, market)
            p, q = model.probability(c), model.probability(c, distance_only=True)
            y = reached(s, i)
            if p is None:
                continue
            ps.append(p)
            dist.append(q)
            ys.append(y)
            b = bins.setdefault(int(p * 10), [0, 0.0, 0])
            b[0] += 1
            b[1] += p
            b[2] += y
            fwd = s.close[i + HORIZON] / s.close[i] - 1
            everyday.setdefault(s.dates[i], []).append(fwd)
            if is_fresh(s, i) and p >= THRESHOLD:
                alert.append((s.dates[i], y, fwd))
            # the day's bar i+HORIZON is a first new high after a quiet spell: was i an alert?
            k = i + HORIZON
            if s.ind["since_high"][k] == 0 and s.ind["since_high"][k - 1] >= FRESH_BARS:
                events += 1
                for level in seen:
                    seen[level] += p >= level
    n = len(ys)
    rate = sum(ys) / n
    base = [rate] * n
    brier = lambda v: fmean((a - b) ** 2 for a, b in zip(v, ys, strict=True))  # noqa: E731
    excess = [f - fmean(everyday[d]) for d, _, f in alert]
    return {
        "days_checked": n,
        "base_rate": rate,
        "brier_model": brier(ps),
        "brier_distance_only": brier(dist),
        "brier_base_rate": brier(base),
        "calibration": [
            {"predicted": b[1] / b[0], "actual": b[2] / b[0], "days": b[0]}
            for _, b in sorted(bins.items())
        ],
        "early_alerts": {
            "alert_days": len(alert),
            "made_new_high_within_week": fmean(y for _, y, _ in alert) if alert else None,
            "mean_next_week_return": fmean(f for *_, f in alert) if alert else None,
            "median_next_week_return": median(f for *_, f in alert) if alert else None,
            "week_ended_higher": fmean(f > 0 for *_, f in alert) if alert else None,
            "mean_return_vs_peers_same_day": fmean(excess) if excess else None,
            "mean_week_all_days": fmean(f for v in everyday.values() for f in v),
        },
        "fresh_highs": events,
        "fresh_highs_flagged_a_week_before": {
            str(k): v / events if events else None for k, v in seen.items()},
    }


CTX: dict = {}


def _trade(job):
    """One entry x exit pair; CTX is inherited by the forked worker."""
    name, (stop, trail, hold, target) = job
    entry, exit_name = name.split("|")
    st = StrategyDef(name, "Record High", "long", CTX["rules"][entry], stop, trail, hold,
                     target_r=target)
    uni, cache = CTX["stocks"], {(s.symbol, name): CTX["signals"][entry][s.symbol]
                                 for s in CTX["stocks"]}
    tr = standalone(uni, st, COSTS, CAPITAL, TRADE_START, END, cache)
    ins = [t for t in tr if t.entry_date < SPLIT]
    oos = [t for t in tr if t.entry_date >= SPLIT]
    stress = trade_metrics(standalone(uni, st, STRESS, CAPITAL, SPLIT, END, cache))
    ok, why = passes_gate(trade_metrics(ins))
    reasons: dict = {}
    for t in oos:
        reasons[t.reason] = reasons.get(t.reason, 0) + 1
    return name, {
        "in_sample": trade_metrics(ins),
        "gate_in_sample": {"passes": ok, "why": why},
        "out_of_sample": trade_metrics(oos),
        "exits_out_of_sample": reasons,
        "random_entry_oos": random_benchmark(oos, {s.symbol: s for s in uni}, st, COSTS, CAPITAL),
        "oos_expectancy_3x_slippage": stress.get("expectancy_r"),
    }


def _signals(job):
    entry, k = job
    s = CTX["stocks"][k]
    rule = CTX["rules"][entry]
    return entry, s.symbol, [i >= WARMUP and rule(s, i) for i in range(len(s))]


def monthly_edge(rows, g, reward) -> dict:
    """Grade minus every-day average, one number per month, so overlapping trades count once."""
    months: dict = {}
    for day, got, result in rows:
        m = months.setdefault((day.year, day.month), ([], []))
        m[1].append(result[reward][1])
        if got == g:
            m[0].append(result[reward][1])
    diff = [fmean(a) - fmean(b) for a, b in months.values() if len(a) >= 5]
    return {"months": len(diff), "mean_edge_r": fmean(diff),
            "t_stat": fmean(diff) / (stdev(diff) / len(diff) ** 0.5)}


def _account(job):
    """One Rs 20 lakh paper account, 2019 onwards: grade-A entries, or random days as control."""
    entry, stop, reward, seed = job
    uni = CTX["stocks"]
    real = CTX["signals"][entry] if entry in CTX["signals"] else {
        k: v[entry] for k, v in CTX["library_signals"].items()}
    name = f"{entry}_1to{reward}"
    st = StrategyDef(name, "Scanner", "long", lambda s, i: False, stop, 999.0,
                     REWARDS[reward], target_r=float(reward))
    cache, rng = {}, Random(seed)
    for s in uni:
        row = real[s.symbol]
        if seed:
            days = [i for i in range(WARMUP, len(s)) if s.dates[i] >= SPLIT
                    and s.ind["turnover20"][i] >= MIN_TURNOVER]
            count = sum(row[i] for i in days)
            chosen = set(rng.sample(days, count))
            row = [i in chosen for i in range(len(s))]
        cache[(s.symbol, name)] = row
    res = portfolio(uni, [st], COSTS, GuardianLimits(capital=CAPITAL), SPLIT, END,
                    lambda *_: True, {}, cache)
    e, m = equity_metrics(res.equity, CAPITAL), trade_metrics(res.trades)
    money = {k: e[k] for k in ("final_equity", "cagr", "max_drawdown_pct", "sharpe")}
    trades = {k: m[k] for k in ("trades", "win_rate", "expectancy_r", "t_stat")}
    return f"{entry} 1:{reward}", seed, money | trades


def _library_signals(k):
    s = CTX["stocks"][k]
    liquid = [x >= MIN_TURNOVER for x in s.ind["turnover20"]]
    return s.symbol, {st.name: [a and b for a, b in zip(signals(s, st), liquid, strict=True)]
                      for st in CTX["library"]}


def _library_trade(job):
    k, reward = job
    st = CTX["library"][k]
    v = st if reward is None else replace(st, trail_atr=999.0, max_hold=REWARDS[reward],
                                          target_r=float(reward), exit_rule=None)
    cache = {(name, st.name): row[st.name] for name, row in CTX["library_signals"].items()}
    tr = standalone(CTX["stocks"], v, COSTS, CAPITAL, STOCK_START, END, cache)
    ins = trade_metrics([t for t in tr if t.exit_date < SPLIT])
    oos = [t for t in tr if t.entry_date >= SPLIT]
    ok, why = passes_gate(ins)
    keep = ("trades", "win_rate", "expectancy_r", "t_stat", "avg_hold_days")
    m = trade_metrics(oos)
    return st.name, "own exit" if reward is None else f"1:{reward}", {
        "gate_in_sample": {"passes": ok, "why": why},
        "in_sample": {x: ins.get(x) for x in keep},
        "out_of_sample": {x: m.get(x) for x in keep},
        "random_entry_oos": random_benchmark(
            oos, {s.symbol: s for s in CTX["stocks"]}, v, COSTS, CAPITAL) if ok else None,
    }


def rule_study(d) -> dict:
    """All 16 library entries at five exits each, liquid days only."""
    CTX["library"] = build_library(d.market)
    with Pool(4) as pool:
        CTX["library_signals"] = dict(
            pool.imap_unordered(_library_signals, range(len(CTX["stocks"])), 4))
    out: dict = {}
    with Pool(4) as pool:
        jobs = [(k, r) for k in range(len(CTX["library"])) for r in (None, 2, 3, 5, 10)]
        for name, reward, v in pool.imap_unordered(_library_trade, jobs):
            out.setdefault(name, {})[reward] = v
    return {k: dict(sorted(v.items())) for k, v in sorted(out.items())}


def trade_study(d) -> dict:
    out: dict = {}
    for kind in ("stocks", "indices"):
        rows = graded_days(d, COSTS, kind == "stocks")
        # the longest wait is 120 bars, so learning days must end six months before the split
        past = tables([r for r in rows if r[0] < date(2018, 7, 1)])
        later = [r for r in rows if r[0] >= SPLIT]
        out[kind] = {"learned_until_mid_2018": past.rows(),
                     "judged_from_2019": tables(later).rows(),
                     "best_reward_learned": {g: past.best_reward(g) for g in "ABCD"},
                     "grade_A_edge_from_2019": {f"1:{r}": monthly_edge(later, "A", r)
                                                for r in REWARDS}}
    accounts: dict = {}
    with Pool(4) as pool:
        for r, seed, v in pool.imap_unordered(
                _account, [("grade_A", STOP_ATR, r, k) for r in (2, 3, 5, 10) for k in range(6)]
                + [(SIGNAL, SIGNAL_STOP_ATR, SIGNAL_REWARD, k) for k in range(21)]):
            accounts.setdefault(r, {})[seed] = v
    out["account_from_2019"] = {
        r: {"signal": v[0], "random_days_mean_cagr": fmean(v[k]["cagr"] for k in v if k),
            "random_days_cagr": sorted(v[k]["cagr"] for k in v if k)}
        for r, v in sorted(accounts.items())}
    sig = signal_days(d, COSTS)
    out["signal_rewards_from_2019"] = tables([r for r in sig if r[0] >= SPLIT]).rows()[SIGNAL]
    m = d.market
    i = m.index_on_or_before(SPLIT)
    out["niftybees_buy_hold_from_2019"] = equity_metrics(
        [(m.dates[k], CAPITAL * m.close[k] / m.open[i + 1]) for k in range(i + 1, len(m))], CAPITAL)
    return out


def r4(x):
    if isinstance(x, float):
        return round(x, 4)
    if isinstance(x, dict):
        return {k: r4(v) for k, v in x.items()}
    return [r4(v) for v in x] if isinstance(x, list) else x


def main(data: Path, out: Path) -> None:
    t0 = time.time()
    out.mkdir(parents=True, exist_ok=True)
    d = load(data, ROOT / "config" / "sector_map.json")
    market, sector_of = d.market, d.sector_of
    stocks, sectors = sorted(d.stocks, key=lambda s: s.symbol), list(d.sectors.values())
    print(f"{len(stocks)} stock series, {len(sectors)} sectors, {time.time() - t0:.0f}s")

    sm = HitModel().fit(sectors, market, SECTOR_START, SPLIT)
    km = HitModel().fit(stocks, market, STOCK_START, SPLIT)
    near = near_high_rule(km, market, THRESHOLD)
    rules = {
        "near_high": near,
        "near_high_sector": with_sector(near, sector_of, sm, market, THRESHOLD),
        "first_high": first_high_rule,
        "first_high_sector": with_sector(first_high_rule, sector_of, sm, market, THRESHOLD),
        "grade_A": grade_rule(market, sector_of),
    }
    CTX.update(stocks=stocks, rules=rules)
    with Pool(4) as pool:
        sig: dict = {k: {} for k in rules}
        for e, name, row in pool.imap_unordered(
            _signals, [(e, k) for e in rules for k in range(len(stocks))], 8
        ):
            sig[e][name] = row
    CTX["signals"] = sig
    print(f"signals {time.time() - t0:.0f}s")
    with Pool(4) as pool:
        trades = dict(pool.imap_unordered(
            _trade, [(f"{e}|{x}", v) for e in rules if e != "grade_A"
            for x, v in EXITS.items()]))
    print(f"entries {time.time() - t0:.0f}s")
    rules_out = rule_study(d)
    print(f"library {time.time() - t0:.0f}s")
    graded = trade_study(d)
    corr = {s.symbol: correlation(s, sector_of(s.symbol)) for s in stocks
            if sector_of(s.symbol) and s.dates[-1] == market.dates[-1]}
    report = {
        "data_to": str(market.dates[-1]),
        "horizon_trading_days": HORIZON,
        "threshold": THRESHOLD,
        "periods": {"learn_sectors": [str(SECTOR_START), "2018-12-31"],
                    "learn_stocks": [str(STOCK_START), "2018-12-31"],
                    "judge": [str(SPLIT), str(END)]},
        "costs": COSTS.source,
        "sectors": judge(sectors, sm, market, SPLIT, END),
        "stocks": judge(stocks, km, market, SPLIT, END),
        "strategies": dict(sorted(trades.items())),
        "graded_trades": graded,
        "library_rules": rules_out,
        "sector_map_correlation": {"median": median(v for v in corr.values() if v is not None),
                                   "below_0.4": {k: v for k, v in corr.items() if v and v < 0.4}},
        "runtime_seconds": round(time.time() - t0),
    }
    (out / "scanner_backtest.json").write_text(json.dumps(r4(report), indent=1) + "\n")
    for k, v in sorted(trades.items()):
        a, b = v["in_sample"], v["out_of_sample"]
        print(f"{k:34s} IS {a['trades']:5d} {a.get('expectancy_r', 0):+.3f}R gate="
              f"{v['gate_in_sample']['passes']!s:5} OOS {b['trades']:5d} win {b['win_rate']:.3f} "
              f"{b['expectancy_r']:+.3f}R t={b['t_stat']:.1f} "
              f"random {v['random_entry_oos']['random_mean_r']:+.3f} "
              f"beats {v['random_entry_oos']['beats_random_pct']:.0f}% "
              f"3xslip {v['oos_expectancy_3x_slippage']:+.3f}")
    for kind in ("stocks", "indices"):
        g = graded[kind]
        print(kind, "best", g["best_reward_learned"])
        for era in ("learned_until_mid_2018", "judged_from_2019"):
            for name, row in g[era].items():
                print(f"  {era[:7]} {name:4s}", row["1:2"]["days"], " ".join(
                    f"{r} {v['hit_rate']:.0%} {v['average_r']:+.2f}" for r, v in row.items()))
        print("  A edge", {r: (round(v["mean_edge_r"], 3), round(v["t_stat"], 1))
                           for r, v in g["grade_A_edge_from_2019"].items()})
    print(json.dumps(r4(graded["account_from_2019"])))
    print("signal", r4(graded["signal_rewards_from_2019"]))
    for k, v in rules_out.items():
        for r, x in v.items():
            if x["gate_in_sample"]["passes"]:
                print("PASS", k, r, r4(x["in_sample"]), r4(x["out_of_sample"]),
                      r4(x["random_entry_oos"]))
    print("nifty", r4({k: graded["niftybees_buy_hold_from_2019"][k]
                       for k in ("cagr", "max_drawdown_pct", "sharpe")}))
    for k in ("sectors", "stocks"):
        print(k, json.dumps(r4(report[k])))
    print("map", r4(report["sector_map_correlation"]), report["runtime_seconds"], "s")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
