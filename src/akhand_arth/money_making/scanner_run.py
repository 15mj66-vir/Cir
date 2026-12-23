"""Run both scanners on a folder of daily data and write one plain report.

`load` reads the data, `learn` builds the past-frequency tables, `report` looks at the last bar.
Everything is advisory: no trade here can reach the paper book without the risk gate and a Yes.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date
from multiprocessing import get_context
from pathlib import Path

from ..contracts import RiskRequest, Side
from ..costs import CostSchedule
from ..risk import evaluate_risk
from .ath_scanner import (
    HORIZON,
    WARMUP,
    HitModel,
    add_high_features,
    load_index,
    load_sector_map,
    scan,
)
from .engine import GuardianLimits
from .features import Series, build_series
from .library import trend_ema_cross
from .trade_scanner import (
    MIN_TURNOVER,
    NOT_AVAILABLE,
    REWARDS,
    SIGNAL,
    SIGNAL_REWARD,
    SIGNAL_STOP_ATR,
    STOP_ATR,
    RewardTable,
    add_trade_features,
    checks,
    grade,
    new_high_odds,
    outcomes,
)

# Sensex: the index itself is not in the data, so an exchange-traded fund that tracks it is used.
BROAD = {"NIFTY 50": "nifty 50", "BANK NIFTY": "nifty bank", "SENSEX (HDFC ETF)": "hdfcsensex"}
MIN_BARS = WARMUP + HORIZON
STEP = 5  # learn from every fifth day; neighbouring days are nearly the same trade


@dataclass
class Data:
    market: Series
    stocks: list[Series]
    sectors: dict[str, Series]
    broad: list[Series]
    owner: dict[str, str]
    missing: list[str]

    def sector_name(self, symbol: str) -> str:
        return self.owner[symbol.split("#")[0]]

    def sector_of(self, symbol: str) -> Series | None:
        return self.sectors.get(self.sector_name(symbol))


def _load_stock(job: tuple[Path, str]) -> list[Series]:
    return [add_trade_features(add_high_features(s)) for s in build_series(*job)]


def _load_index(job: tuple[Path, str]) -> Series | None:
    s = load_index(*job)
    return add_trade_features(add_high_features(s)) if len(s) >= MIN_BARS else None


def _map(fn, jobs: Sequence, workers: int) -> list:
    if workers <= 1:
        return [fn(j) for j in jobs]
    with get_context().Pool(workers) as pool:
        return pool.map(fn, jobs, 2)


def load(folder: str | Path, sector_map: str | Path, workers: int = 4) -> Data:
    folder = Path(folder)
    members = load_sector_map(sector_map)
    owner = {sym.upper(): sec for sec, syms in members.items() for sym in syms}
    found = [s for s in owner if (folder / f"{s.lower()}.csv").exists()]
    missing = sorted(set(owner) - set(found))
    market = add_high_features(build_series(folder / "niftybees.csv", "NIFTYBEES")[-1])
    parts = _map(_load_stock, [(folder / f"{s.lower()}.csv", s) for s in found], workers)
    jobs = []
    for label, stem in [*((k, k) for k in members), *BROAD.items()]:
        if (folder / f"{stem}.csv").exists():
            jobs.append((folder / f"{stem}.csv", label))
        else:
            missing.append(label)
    indices = {s.symbol: s for s in _map(_load_index, jobs, workers) if s is not None}
    return Data(
        market=market,
        stocks=[s for part in parts for s in part],
        sectors={k: indices[k] for k in members if k in indices},
        broad=[indices[k] for k in BROAD if k in indices],
        owner=owner,
        missing=missing,
    )


def _graded_days(job) -> list[tuple[date, str, dict]]:
    """(day, grade, outcomes) for every fifth liquid day of one instrument."""
    s, market, sector, costs, kind = job
    out = []
    for i in range(WARMUP, len(s) - 1, STEP):
        if kind == "stock" and not s.ind["turnover20"][i] >= MIN_TURNOVER:
            continue
        g = grade(checks(s, i, market, sector, broad=kind == "broad"))
        result = outcomes(s, i, costs) if g else None
        if g and result:
            out.append((s.dates[i], g, result))
    return out


def graded_days(data: Data, costs: CostSchedule, stocks: bool, workers: int = 4) -> list:
    if stocks:
        jobs = [(s, data.market, data.sector_of(s.symbol), costs, "stock") for s in data.stocks]
    else:
        jobs = [(s, data.market, None, costs, "sector") for s in data.sectors.values()]
        jobs += [(s, data.market, None, costs, "broad") for s in data.broad]
    return [row for part in _map(_graded_days, jobs, workers) for row in part]


def signal_days(data: Data, costs: CostSchedule) -> list:
    """Every past day the validated signal fired in a liquid stock, with its outcomes."""
    out = []
    for s in data.stocks:
        for i in range(WARMUP, len(s) - 1):
            if s.ind["turnover20"][i] >= MIN_TURNOVER and trend_ema_cross(s, i):
                result = outcomes(s, i, costs, SIGNAL_STOP_ATR)
                if result:
                    out.append((s.dates[i], SIGNAL, result))
    return out


@dataclass
class Learned:
    stock_highs: HitModel
    sector_highs: HitModel
    stock_rewards: RewardTable
    index_rewards: RewardTable
    signal_rewards: RewardTable


def tables(rows: list) -> RewardTable:
    table = RewardTable()
    for _, g, result in rows:
        table.add(g, result)
    return table


def learn(data: Data, costs: CostSchedule, workers: int = 4) -> Learned:
    """Tables for live use: all history whose outcome is already known."""
    start, before = date(2010, 1, 1), date.max
    return Learned(
        stock_highs=HitModel().fit(data.stocks, data.market, start, before),
        sector_highs=HitModel().fit(data.sectors.values(), data.market, start, before),
        stock_rewards=tables(graded_days(data, costs, True, workers)),
        index_rewards=tables(graded_days(data, costs, False, workers)),
        signal_rewards=tables(signal_days(data, costs)),
    )


def _odds(table: RewardTable, g: str) -> dict[str, dict]:
    return {
        f"1:{r}": {"hit_rate": round(t.hits / t.n, 3), "average_r": round(t.mean, 3)}
        for r in REWARDS if (t := table.cells.get((g, r))) is not None and t.n >= table.min_days
    }


def _plan(s: Series, reward: int, stop_atr: float, costs: CostSchedule,
          limits: GuardianLimits) -> dict | None:
    i = len(s) - 1
    entry, dist = s.close[i], stop_atr * s.ind["atr"][i]
    stop = entry - dist
    if stop <= 0:
        return None
    decision = evaluate_risk(RiskRequest(
        capital=limits.capital, risk_fraction=limits.risk_fraction, entry_price=entry,
        stop_price=stop, side=Side.BUY, estimated_round_trip_cost=costs.fixed_round_trip,
        estimated_cost_per_unit=costs.planned_per_unit(entry, stop)))
    if not decision.allowed:
        return None
    cap = int(limits.max_position_notional_fraction * limits.capital / entry)
    units = min(int(decision.units), cap)
    if units < 1:
        return None
    return {
        "side": "BUY", "entry_near": round(entry, 2), "stop": round(stop, 2),
        "target": round(entry + reward * dist, 2), "risk_reward": f"1:{reward}",
        "wait_at_most_trading_days": REWARDS[reward], "quantity": units,
        "planned_loss": round(decision.estimated_loss * units / decision.units, 2),
    }


def _assess(s: Series, data: Data, learned: Learned, costs: CostSchedule,
            limits: GuardianLimits, kind: str) -> dict | None:
    i = len(s) - 1
    sector = data.sector_of(s.symbol) if kind == "stock" else None
    answers = checks(s, i, data.market, sector, broad=kind == "broad")
    g = grade(answers)
    if g is None:
        return None
    table = learned.stock_rewards if kind == "stock" else learned.index_rewards
    highs = learned.stock_highs if kind == "stock" else learned.sector_highs
    new_high = new_high_odds(s, i, highs, data.market)
    best = table.best_reward(g)
    watch = best is not None and g == "A" and kind == "stock"
    return {
        "name": s.symbol.split("#")[0], "kind": kind,
        "sector": data.sector_name(s.symbol) if kind == "stock" else None,
        "close": round(s.close[i], 2), "grade": g,
        "passed": [k for k, v in answers.items() if v],
        "failed": [k for k, v in answers.items() if v is False],
        "no_data": [k for k, v in answers.items() if v is None],
        "new_high_within_week": None if new_high is None else round(new_high, 3),
        "odds_by_reward": _odds(table, g), "best_reward": f"1:{best}" if best else None,
        "plan": _plan(s, best, STOP_ATR, costs, limits) if watch else None,
    }


def _trade(s: Series, answers: dict, learned: Learned, costs: CostSchedule,
           limits: GuardianLimits) -> dict | None:
    """The validated signal on the last bar, or None. The checks are shown, not used to filter."""
    if not trend_ema_cross(s, len(s) - 1):
        return None
    plan = _plan(s, SIGNAL_REWARD, SIGNAL_STOP_ATR, costs, limits)
    if plan is None:
        return None
    return answers | {"signal": SIGNAL, "plan": plan, "best_reward": f"1:{SIGNAL_REWARD}",
                      "odds_by_reward": _odds(learned.signal_rewards, SIGNAL)}


def report(data: Data, learned: Learned, costs: CostSchedule,
           limits: GuardianLimits | None = None, top: int = 10) -> dict:
    limits = limits or GuardianLimits()
    last = data.market.dates[-1]
    highs = scan(list(data.sectors.values()), data.stocks, data.sector_name,
                 learned.sector_highs, learned.stock_highs, data.market)
    indices = [_assess(s, data, learned, costs, limits, "broad")
               for s in data.broad if s.dates[-1] == last]
    pairs = [(s, _assess(s, data, learned, costs, limits, "stock")) for s in data.stocks
             if s.dates[-1] == last and s.ind["turnover20"][-1] >= MIN_TURNOVER]
    pairs = [(s, a) for s, a in pairs if a]

    def rank(a: dict) -> tuple:
        return -len(a["passed"]), -(a["new_high_within_week"] or 0), a["name"]

    trades = [t for s, a in pairs if (t := _trade(s, a, learned, costs, limits))]
    trades.sort(key=rank)
    taken = {t["name"] for t in trades}
    watch = sorted((a for _, a in pairs if a["plan"] and a["name"] not in taken), key=rank)
    return {
        "as_of": str(last),
        "decision": "CANDIDATES" if trades else "NO TRADE",
        "indices": [a for a in indices if a],
        "sectors": [asdict(c) for c in highs["sectors"]],
        "record_high_watch": [asdict(c) for c in highs["stocks"][:top]],
        "trades": trades[:top],
        "trades_warning": "Beat random entries per trade but not as a full account. The far target "
                          "is rarely hit; most trades end at the stop or the time limit.",
        "watchlist": watch[:top],
        "watchlist_warning": "Grade A did not beat random entry days after 2019. Not a trade call.",
        "stocks_scanned": len(pairs),
        "not_available": NOT_AVAILABLE,
        "stale_or_missing": sorted({*highs["stale"], *data.missing}),
        "note": "Advisory and paper only. Odds are past frequencies on today's large companies, "
                "which flatters them. Each trade needs the risk gate and your Yes/No.",
    }


def _line(a: dict) -> str:
    p = a["plan"]
    odds = "  ".join(f"{k} {v['hit_rate']:.0%}" for k, v in a["odds_by_reward"].items()
                     if k in ("1:2", "1:3", "1:5", "1:10"))
    return (f"  {a['name']:<11} grade {a['grade']}  near {p['entry_near']}  stop {p['stop']}  "
            f"target {p['target']} ({p['risk_reward']})  qty {p['quantity']}  "
            f"risk Rs {p['planned_loss']:.0f}  past hits: {odds or 'too few'}")


def to_text(r: dict) -> str:
    out = [f"Scan of {r['as_of']}: {r['decision']}", "", "INDICES"]
    for a in r["indices"]:
        out.append(f"  {a['name']:<18} grade {a['grade']}  passed {', '.join(a['passed']) or '-'}")
    out += ["", "SECTORS: chance of a new closing high within a week"]
    for c in r["sectors"]:
        out.append(f"  {c['name']:<26} {c['probability']:>4.0%}  {c['distance_pct']:>5.1f}% below"
                   f"  {c['state']}")
    out += ["", f"TRADES (paper; each needs your Yes/No): {r['trades_warning']}"]
    out += [_line(a) for a in r["trades"]] or ["  none today"]
    out += ["", f"WATCHLIST: {r['watchlist_warning']}"]
    out += [_line(a) for a in r["watchlist"]] or ["  none today"]
    return "\n".join([*out, "", r["note"]])
