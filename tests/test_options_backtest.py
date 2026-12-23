from datetime import date, datetime, time

import pytest

from akhand_arth.bars import Bar
from akhand_arth.contracts import Side
from akhand_arth.options_backtest import (
    IST,
    LegConfig,
    OptionsBacktestConfig,
    StrikeRule,
    next_expiry,
    round_tick,
    run_options_backtest,
    select_strike,
    summarise,
    trading_years,
)
from akhand_arth.synthetic import intraday_bars

MONDAY = date(2026, 1, 5)


def bar(hh, mm, o, h=None, lo=None, c=None, day=MONDAY):
    c = o if c is None else c
    h = max(o, c) if h is None else h
    lo = min(o, c) if lo is None else lo
    at = datetime.combine(day, time(hh, mm), IST)
    return Bar(time=at, open=o, high=h, low=lo, close=c, volume=1)


def linear(kind, strike, spot, at, expiry):
    """Premium moves one for one with spot: easy to reason about in tests."""
    move = spot - strike
    return max(0.05, 100 + (move if kind == "call" else -move))


def config(*legs, **kw):
    base = dict(
        underlying="NIFTY",
        lot_size=75,
        strike_step=50,
        legs=legs,
        cost_per_order=0,
        cost_pct_of_turnover=0,
        slippage_pct=0,
    )
    return OptionsBacktestConfig(**(base | kw))


def short(kind="call", **kw):
    return LegConfig(kind=kind, side=Side.SELL, **kw)


def run(cfg, bars):
    return run_options_backtest(cfg, bars, pricer=linear, premium_source="test")


def test_strike_selection_rules():
    flat = lambda k: 0.0  # noqa: E731
    assert select_strike(StrikeRule(), "call", 24_020, 50, flat) == 24_000
    assert select_strike(StrikeRule(offset=2), "call", 24_000, 50, flat) == 24_100
    assert select_strike(StrikeRule(offset=2), "put", 24_000, 50, flat) == 23_900
    near = StrikeRule(mode="premium_near", premium=40)
    assert select_strike(near, "call", 24_000, 50, lambda k: 100 - (k - 24_000) / 5) == 24_300
    with pytest.raises(ValueError, match="premium"):
        StrikeRule(mode="premium_near")


def test_square_off_at_exit_time_and_pnl():
    bars = [bar(9, 20, 24_000), bar(10, 0, 24_010), bar(15, 15, 23_980), bar(15, 20, 23_000)]
    result = run(config(short()), bars)
    (day,) = result.days
    (leg,) = day.legs
    assert (leg.strike, leg.entry, leg.exit, leg.reason) == (24_000, 100, 80, "square_off")
    assert leg.net_pnl == 20 * 75
    assert day.expiry == date(2026, 1, 6)
    assert result.premium_source == "test"


def test_stop_loss_is_checked_before_target_and_fills_at_the_stop():
    bars = [bar(9, 20, 24_000), bar(9, 25, 24_000, h=24_040, lo=23_900, c=24_000)]
    cfg = config(short(stop_loss_pct=0.3, target_pct=0.5))
    (leg,) = run(cfg, bars).days[0].legs
    assert (leg.exit, leg.reason) == (130, "stop_loss")


def test_gap_through_stop_fills_at_the_open():
    bars = [bar(9, 20, 24_000), bar(9, 25, 24_080, c=24_080)]
    (leg,) = run(config(short(stop_loss_pct=0.3)), bars).days[0].legs
    assert (leg.exit, leg.reason) == (180, "stop_loss")


def test_target_on_a_short_put():
    bars = [bar(9, 20, 24_000), bar(9, 25, 24_000, h=24_060, c=24_010)]
    (leg,) = run(config(short("put", target_pct=0.5)), bars).days[0].legs
    assert (leg.exit, leg.reason) == (50, "target")


def test_trailing_stop_locks_profit():
    # premium falls 100 -> 70 (30%): with trail every 10% by 10%, the 30% stop moves to entry.
    bars = [
        bar(9, 20, 24_000),
        bar(9, 25, 23_970),
        bar(9, 30, 23_970, h=24_001, c=23_990),
    ]
    cfg = config(short(stop_loss_pct=0.3, trail_every_pct=0.1, trail_by_pct=0.1))
    (leg,) = run(cfg, bars).days[0].legs
    assert (leg.exit, leg.reason) == (100, "stop_loss")


def test_re_entry_after_stop_at_the_new_atm():
    bars = [
        bar(9, 20, 24_000),
        bar(9, 25, 24_040, h=24_040, c=24_040),
        bar(9, 30, 24_040),
        bar(15, 15, 24_040),
    ]
    legs = run(config(short(stop_loss_pct=0.3, re_entries=1)), bars).days[0].legs
    assert [t.reason for t in legs] == ["stop_loss", "square_off"]
    assert legs[1].strike == 24_050


def test_all_legs_closed_ends_the_day():
    bars = [bar(9, 20, 24_000), bar(9, 25, 24_040), bar(9, 30, 24_040)]
    day = run(config(short(stop_loss_pct=0.3)), bars).days[0]
    assert day.exit_reason == "all_legs_closed"


def test_strategy_stop_loss_closes_every_leg():
    bars = [bar(9, 20, 24_000), bar(9, 25, 24_020), bar(9, 30, 24_030)]
    cfg = config(short(), short("put", strike=StrikeRule(offset=4)), strategy_stop_loss=1_000)
    day = run(cfg, bars).days[0]
    assert day.exit_reason == "strategy_stop_loss"
    assert {t.reason for t in day.legs} == {"strategy_stop_loss"}
    assert len(day.legs) == 2


def test_strategy_target():
    bars = [bar(9, 20, 24_000), bar(9, 25, 23_980)]
    day = run(config(short(), strategy_target=1_000), bars).days[0]
    assert day.exit_reason == "strategy_target"
    assert day.net_pnl == 1_500


def test_costs_and_slippage():
    bars = [bar(9, 20, 24_000), bar(15, 15, 24_000)]
    cfg = config(short(), cost_per_order=20, cost_pct_of_turnover=0.001, slippage_pct=0.01)
    (leg,) = run(cfg, bars).days[0].legs
    assert (leg.entry, leg.exit) == (99, 101)
    assert leg.gross_pnl == -150
    assert leg.costs == round(40 + 99 * 75 * 0.001 + 101 * 75 * 0.001, 2)


def test_days_without_entry_or_on_excluded_weekdays_are_skipped():
    late = [bar(15, 15, 24_000)]
    assert run(config(short()), late).days == ()
    tuesday = [bar(9, 20, 24_000, day=date(2026, 1, 6)), bar(10, 0, 24_000, day=date(2026, 1, 6))]
    assert run(config(short(), weekdays=frozenset({0})), tuesday).days == ()


def test_bars_must_increase():
    with pytest.raises(ValueError, match="increasing"):
        run(config(short()), [bar(9, 20, 24_000), bar(9, 20, 24_000)])


def test_config_validation():
    with pytest.raises(ValueError, match="before exit"):
        config(short(), entry_time=time(15, 20), exit_time=time(15, 0))
    with pytest.raises(ValueError, match="weekdays"):
        config(short(), weekdays=frozenset({5}))
    with pytest.raises(ValueError, match="together"):
        short(stop_loss_pct=0.3, trail_every_pct=0.1)
    with pytest.raises(ValueError, match="trailing"):
        short(trail_every_pct=0.1, trail_by_pct=0.1)


def test_trading_clock_and_expiry():
    assert next_expiry(MONDAY, 1) == date(2026, 1, 6)
    assert next_expiry(date(2026, 1, 7), 1) == date(2026, 1, 13)
    at = datetime.combine(MONDAY, time(15, 0), IST)
    assert trading_years(at, date(2026, 1, 6)) == pytest.approx((30 + 375) / (252 * 375))
    friday = datetime.combine(date(2026, 1, 9), time(9, 0), IST)
    assert trading_years(friday, date(2026, 1, 13)) == pytest.approx(3 * 375 / (252 * 375))
    closed = datetime.combine(MONDAY, time(16, 0), IST)
    assert trading_years(closed, MONDAY) == pytest.approx(1 / (252 * 375))
    with pytest.raises(ValueError, match="before"):
        trading_years(at, date(2026, 1, 1))
    assert round_tick(0.01) == 0.05
    assert round_tick(101.27) == 101.25


def test_model_pricer_run_is_labelled_and_summarised():
    bars = intraday_bars(10, seed=3)
    cfg = config(short(stop_loss_pct=0.5), short("put", stop_loss_pct=0.5))
    result = run_options_backtest(cfg, bars)
    assert "not traded prices" in result.premium_source
    s = result.summary
    assert s["days_traded"] == 10
    assert s["win_days"] + s["loss_days"] <= 10
    assert set(s["by_weekday"]) <= {"Mon", "Tue", "Wed", "Thu", "Fri"}
    assert sum(s["monthly"].values()) == pytest.approx(s["net_pnl"], abs=0.05)


def test_summary_streaks_and_drawdown():
    from akhand_arth.options_backtest import DayResult

    def day(n, pnl):
        return DayResult(
            day=date(2026, 1, n),
            expiry=date(2026, 1, n),
            spot_at_entry=1,
            exit_reason="x",
            legs=(),
            net_pnl=pnl,
        )

    s = summarise([day(5, 100), day(6, -50), day(7, -70), day(8, 30)])
    assert s["max_drawdown"] == 120
    assert s["max_consecutive_loss_days"] == 2
    assert s["profit_factor"] == round(130 / 120, 3)
    assert summarise([])["win_rate"] is None


def test_intraday_bars_shape_and_validation():
    bars = intraday_bars(2, minutes=15)
    assert len(bars) == 50
    assert bars[0].time.astimezone(IST).time() == time(9, 15)
    assert {b.time.astimezone(IST).weekday() for b in bars} <= {0, 1, 2, 3, 4}
    with pytest.raises(ValueError):
        intraday_bars(1, minutes=7)


def test_backtest_api_runs_on_synthetic_bars_only_as_research(tmp_path, costs):
    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app

    token = "t" * 40
    settings = Settings(
        capital=1_000_000,
        costs=costs,
        owner="o",
        limits={"max_open_risk": 10_000, "max_open_trades": 2, "max_daily_loss": 10_000},
    )
    client = TestClient(
        create_app(settings, token, tmp_path), headers={"Authorization": f"Bearer {token}"}
    )
    legs = [{"kind": "call", "side": "sell", "stop_loss_pct": 0.3}]
    body = {
        "config": {"underlying": "NIFTY", "lot_size": 75, "strike_step": 50, "legs": legs},
        "synthetic": {"days": 5, "seed": 2},
    }
    reply = client.post("/v1/backtest/options", json=body)
    assert reply.status_code == 200, reply.text
    data = reply.json()
    assert data["summary"]["days_traded"] == 5
    assert data["paper_only"] is True and data["bar_source"].startswith("SYNTHETIC")
    assert client.post("/v1/backtest/options", json={"config": body["config"]}).status_code == 422
