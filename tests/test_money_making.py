from datetime import date, timedelta
from math import sin

import pytest

from akhand_arth.costs import CostSchedule
from akhand_arth.money_making.department import today as department_today
from akhand_arth.money_making.engine import (
    GuardianLimits,
    Trade,
    portfolio,
    signals,
    standalone,
    walk_trade,
)
from akhand_arth.money_making.features import Series, compute, split_on_jumps
from akhand_arth.money_making.library import StrategyDef, build_library
from akhand_arth.money_making.regimes import Trend, trend_at
from akhand_arth.money_making.scoring import composite_score, passes_gate
from akhand_arth.money_making.selector import Selection, select
from akhand_arth.money_making.validation import (
    by_regime,
    equity_metrics,
    monte_carlo,
    random_benchmark,
    trade_metrics,
)

COSTS = CostSchedule(
    source="test",
    as_of=date(2026, 12, 21),
    brokerage_per_order=20,
    buy_tax_rate=0.00002,
    sell_tax_rate=0.0005,
    exchange_rate=0.0000193,
    gst_rate=0.18,
    slippage_rate=0.0005,
)
CAP = 2_000_000


def make(closes, symbol="X", start=date(2015, 1, 1)):
    n = len(closes)
    days = [start + timedelta(days=k) for k in range(n)]
    o = [closes[0]] + closes[:-1]
    h = [max(a, b) * 1.01 for a, b in zip(o, closes, strict=True)]
    lo = [min(a, b) * 0.99 for a, b in zip(o, closes, strict=True)]
    return compute(Series(symbol, days, o, h, lo, list(closes), [1e6] * n, [None] * n))


def trend_series(n=600, drift=0.002, symbol="UP"):
    c, x = [], 100.0
    for k in range(n):
        x *= 1 + drift + 0.01 * sin(k / 5)
        c.append(x)
    return make(c, symbol)


def test_rolling_high_excludes_today():
    s = make([100 + k for k in range(80)])
    assert s.ind["hh55"][79] == max(s.high[24:79])
    assert s.close[79] < s.high[79]  # the bar's own high never counts in its own breakout level


def test_regime_detects_uptrend():
    s = trend_series()
    assert trend_at(s, len(s) - 1) in (Trend.BULL, Trend.STRONG_BULL)


def test_split_on_jumps_cuts_corporate_action():
    c = [100.0] * 400 + [50.0] * 400
    parts = split_on_jumps(make(c))
    assert [len(p) for p in parts] == [400, 400]
    assert parts[1].symbol == "X#2"


def test_walk_trade_respects_planned_risk_and_stops():
    s = trend_series()
    st = StrategyDef("always", "Test", "long", lambda s, i: True, 2.5, 3, 20)
    t = walk_trade(s, 300, st, COSTS, CAP)
    assert t is not None and t.entry_date == s.dates[301]
    assert t.planned_loss <= 0.005 * CAP + 1e-6
    assert t.exit_index - t.entry_index + 1 <= 20


def test_signals_use_no_future_bars():
    s = trend_series()
    lib = build_library(s)
    full = {st.name: signals(s, st) for st in lib}
    cut = make(s.close[:400], "UP")
    for st in build_library(cut):
        assert signals(cut, st)[:399] == full[st.name][:399]


def test_portfolio_never_breaches_guardian_limits():
    universe = [trend_series(symbol=f"S{k}", drift=0.001 + k * 0.0003) for k in range(6)]
    lib = build_library(universe[0])
    cache = {(s.symbol, st.name): signals(s, st) for s in universe for st in lib}
    limits = GuardianLimits(capital=CAP, max_positions=3)
    res = portfolio(
        universe,
        lib,
        COSTS,
        limits,
        universe[0].dates[250],
        universe[0].dates[-1],
        lambda st, d: True,
        {},
        cache,
    )
    assert res.trades
    assert all(t.planned_loss <= 0.005 * CAP + 1e-6 for t in res.trades)
    # never more than 3 positions open on any day
    for d in universe[0].dates[250:]:
        live = [t for t in res.trades if t.entry_date <= d < t.exit_date]
        assert len(live) <= 3


def test_daily_loss_limit_blocks_entries():
    c = [100.0 + k * 0.5 for k in range(400)]
    c[300:] = [x * 0.5 for x in c[300:]]  # a crash day after positions are open
    s = make(c)
    s.open[300] = s.close[300]  # the crash happens as a gap at the open
    st = StrategyDef("always", "Test", "long", lambda s, i: True, 2.5, 3, 5)
    cache = {(s.symbol, st.name): [True] * len(s)}
    limits = GuardianLimits(capital=CAP, max_positions=1, max_position_notional_fraction=1.0)
    res = portfolio(
        [s], [st], COSTS, limits, s.dates[250], s.dates[-1], lambda st, d: True, {}, cache
    )
    assert res.blocked_days >= 1


def _trade(r, day):
    return Trade("X", "s", "long", day, day, 1, 1, 1, r * 10000, 10000, "t", 0, 1)


def test_score_and_gate():
    def days(k):
        return date(2015 + k % 5, 1, 1)

    good = trade_metrics([_trade(2.0 if k % 2 else -1, days(k)) for k in range(80)])
    bad = trade_metrics([_trade(0.5 if k % 2 else -1, days(k)) for k in range(80)])
    assert 0 <= composite_score(bad) < composite_score(good) <= 100
    assert passes_gate(good)[0] and not passes_gate(bad)[0]
    assert not passes_gate(trade_metrics([_trade(1, date(2015, 1, 1))] * 5))[0]


def test_selector_ignores_future_trades():
    past = [_trade(2.0 if k % 2 else -1, date(2015, 1, 1) + timedelta(days=k)) for k in range(80)]
    future = [_trade(-1, date(2025, 1, 1) + timedelta(days=k)) for k in range(500)]
    sel = select({"s": past + future}, date(2020, 1, 1), lambda d: "bull")
    assert "s" in sel.active and sel.allows("s", "bull") and not sel.allows("s", "bear")


def test_monte_carlo_orders_percentiles():
    mc = monte_carlo([1, -1, 2, -1, -1, 3, -1] * 10)
    assert mc["median_max_dd_r"] <= mc["p95_max_dd_r"] <= mc["p99_max_dd_r"]


def test_standalone_trades_do_not_overlap_per_symbol():
    s = trend_series()
    st = StrategyDef("always", "Test", "long", lambda s, i: True, 2.5, 3, 10)
    tr = standalone([s], st, COSTS, CAP, s.dates[250], s.dates[-1])
    assert all(a.exit_index <= b.entry_index for a, b in zip(tr, tr[1:], strict=False))


def test_department_today_emits_only_current_date_allowed_advisory_proposals():
    s = trend_series(n=600)
    older = make(s.close[:-1], "OLD")
    strategy = StrategyDef("always", "Trend", "long", lambda series, i: True, 2.5, 3, 20)
    selection = Selection(
        cutoff=s.dates[-1], active={"always": 82.5},
        regimes={"always": {"strong_bull", "bull"}},
    )
    limits = GuardianLimits(capital=CAP, risk_fraction=0.005, max_positions=3)
    result = department_today([s, older], [strategy], s, selection, COSTS, limits)
    assert result["as_of"] == str(s.dates[-1])
    assert result["decision"] == "TRADE"
    assert len(result["proposals"]) == 1
    proposal = result["proposals"][0]
    assert proposal["symbol"] == "UP"
    assert proposal["quantity"] > 0
    assert proposal["planned_loss"] <= CAP * 0.005
    assert proposal["note"].startswith("advisory; paper only")
    assert result["active_strategies"] == {"always": 82.5}


def test_department_today_returns_no_trade_when_selection_blocks_strategy():
    s = trend_series(n=600)
    strategy = StrategyDef("always", "Trend", "long", lambda series, i: True)
    selection = Selection(cutoff=s.dates[-1])
    result = department_today([s], [strategy], s, selection, COSTS)
    assert result["decision"] == "NO TRADE"
    assert result["proposals"] == []


def test_department_today_ignores_non_current_symbols_and_catches_rule_errors():
    s = trend_series(n=600)
    stale = make(s.close[:-1], "STALE")
    broken = StrategyDef(
        "broken", "Test", "long", lambda series, i: 1 / 0, 2.5, 3, 20
    )
    selection = Selection(
        cutoff=s.dates[-1], active={"broken": 90},
        regimes={"broken": {"strong_bull", "bull"}},
    )
    result = department_today([stale, s], [broken], s, selection, COSTS)
    assert result["decision"] == "NO TRADE"
    assert result["proposals"] == []


def test_equity_metrics_calculates_drawdown_cagr_and_yearly_returns():
    curve = [
        (date(2024, 1, 1), 100_000.0),
        (date(2024, 7, 1), 110_000.0),
        (date(2025, 1, 1), 99_000.0),
        (date(2025, 7, 1), 120_000.0),
    ]
    result = equity_metrics(curve, 100_000.0)
    assert result["final_equity"] == 120_000.0
    assert result["max_drawdown_pct"] == pytest.approx(0.10)
    assert result["max_drawdown_window"] == ["2024-07-01", "2025-01-01"]
    assert result["total_return"] == pytest.approx(0.20)
    assert result["cagr"] is not None
    assert set(result["yearly_return"]) == {"2024", "2025"}


def test_equity_metrics_handles_short_flat_and_nonpositive_final_curves():
    assert equity_metrics([(date(2024, 1, 1), 100_000.0)], 100_000.0) == {}
    flat = equity_metrics(
        [(date(2024, 1, 1), 100_000.0), (date(2024, 2, 1), 100_000.0)],
        100_000.0,
    )
    assert flat["sharpe"] is None and flat["sortino"] is None
    loss = equity_metrics(
        [(date(2024, 1, 1), 100_000.0), (date(2025, 1, 1), 0.0)],
        100_000.0,
    )
    assert loss["cagr"] is None and loss["max_drawdown_pct"] == 1.0


def test_trade_metrics_handles_empty_all_winning_and_all_losing_samples():
    assert trade_metrics([]) == {"trades": 0}
    winners = trade_metrics([_trade(1.0, date(2024, 1, 1))])
    assert winners["win_rate"] == 1.0
    assert winners["profit_factor"] is None
    assert winners["payoff_ratio"] is None
    losers = trade_metrics([
        _trade(-1.0, date(2024, 1, 1)),
        _trade(-0.5, date(2024, 2, 1)),
    ])
    assert losers["win_rate"] == 0.0
    assert losers["profit_factor"] == 0.0
    assert losers["avg_win_r"] == 0.0
    assert losers["sortino_monthly"] is not None


def test_random_benchmark_is_seeded_and_reports_random_entry_comparison():
    s = trend_series(n=600)
    strategy = StrategyDef("always", "Trend", "long", lambda series, i: True, 2.5, 3, 20)
    actual = walk_trade(s, 300, strategy, COSTS, CAP)
    assert actual is not None
    args = ([actual], {"UP": s}, strategy, COSTS, CAP)
    first = random_benchmark(*args, runs=8, seed=19)
    second = random_benchmark(*args, runs=8, seed=19)
    assert first == second
    assert 0 <= first["beats_random_pct"] <= 100
    assert "random_mean_r" in first
    assert random_benchmark([], {"UP": s}, strategy, COSTS, CAP) == {}


def test_by_regime_groups_only_classified_trades():
    trades = [
        _trade(2.0, date(2024, 1, 1)),
        _trade(-1.0, date(2024, 1, 2)),
        _trade(0.5, date(2024, 1, 3)),
    ]
    result = by_regime(
        trades, lambda day: "bull" if day.day < 3 else None
    )
    assert result == {"bull": {"trades": 2, "expectancy_r": 0.5}}
