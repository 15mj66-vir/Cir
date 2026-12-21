from dataclasses import replace
from datetime import date, timedelta

import pytest

from akhand_arth.costs import CostSchedule
from akhand_arth.money_making import intraday_options as io

COSTS = CostSchedule(
    source="test",
    as_of=date(2026, 12, 21),
    brokerage_per_order=20,
    buy_tax_rate=0.00003,
    sell_tax_rate=0.0015,
    exchange_rate=0.0003563,
    gst_rate=0.18,
    slippage_rate=0,
)
F = io.Fills(COSTS)
N = io.MINUTES


def bars(prices, volume=1000.0, oi=1000.0):
    p = list(prices)
    return io.OptionBars(p[:], p[:], p[:], p[:], [volume] * N, [oi] * N)


def day(n, spot, expiry=True):
    """Options priced as intrinsic value plus a flat Rs 60, so premium follows the index."""
    d0 = date(2026, 1, 1) + timedelta(days=n)
    s = [spot(m) for m in range(N)]
    d = io.Day(d0, d0 if expiry else d0 + timedelta(days=1), s[:], [x + 2 for x in s],
               [x - 2 for x in s], s[:])  # fmt: skip
    for k in range(24000, 26001, 50):
        d.options[(k, "C")] = bars(max(x - k, 0) + 60 for x in s)
        d.options[(k, "P")] = bars(max(k - x, 0) + 60 for x in s)
    return d


def wave(m):
    return 25000 + 40 * ((m // 20) % 2) + (m % 20)


def context(last, **kw):
    return io.build_contexts([*(day(i, wave) for i in range(16)), day(16, last, **kw)])[-1]


def always(sign):
    return replace(io.SCALPING[0], rule=lambda x, k: sign, per_day=1, target_vwap=False)


def test_rising_index_pays_a_call_and_hurts_a_put():
    x = context(lambda m: 25000 + m)
    call, put = io.run_buy(x, always(1), F)[0], io.run_buy(x, always(-1), F)[0]
    assert call.symbol.endswith("CE") and call.net_pnl > 0
    assert put.symbol.endswith("PE") and put.reason in ("stop", "time")
    assert put.net_pnl < 0


def test_entry_is_the_next_minute_open_and_risk_stays_in_the_ceiling():
    x = context(lambda m: 25000 + m)
    t = io.run_buy(x, always(1), F)[0]
    strike = int(t.symbol.split()[1][:-2])
    assert t.entry == x.d.options[(strike, "C")].open[t.entry_index]
    assert t.entry_index % io.BAR == 0
    assert t.planned_loss <= 10_000
    assert t.units % F.lot == 0


def test_gap_through_the_stop_fills_at_the_gap_not_the_stop():
    x = context(lambda m: 25024 if m < 45 else 24500)
    t = io.walk_buy(x, always(1), 7, 1, F)
    assert t.reason == "stop"
    assert t.entry == 84 and t.exit == 60  # the price after the gap, below the stop


def test_no_trade_when_the_option_did_not_print():
    x = context(lambda m: 25000 + m)
    for b in x.d.options.values():
        b.open[:] = [io.NaN] * N
    assert io.run_buy(x, always(1), F) == []
    assert io.run_sell(x, io.SELLING[0], F) == []


def test_indicators_do_not_see_the_future():
    calm = context(lambda m: wave(m))
    crash = context(lambda m: wave(m) if m < 200 else 24000)
    k, i = 30, calm.base + 30
    for name in ("ema20", "ema50", "atr", "adx"):
        assert getattr(calm, name)[i] == getattr(crash, name)[i]
    assert calm.vwap[k] == crash.vwap[k] and calm.flow[k] == crash.flow[k]
    for st in io.DIRECTIONAL:
        if st.name != "buy_last_half_hour":
            assert [st.rule(calm, j) for j in range(18, 40)] == [
                st.rule(crash, j) for j in range(18, 40)
            ]


def test_opening_range_rule():
    up = context(lambda m: 25000 if m < 30 else 25050)
    dn = context(lambda m: 25000 if m < 30 else 24950)
    assert io.orb_15(up, 4) == 0
    assert io.orb_15(up, 6) == 1 and io.orb_15(dn, 6) == -1


def test_liquidity_sweep_needs_the_level_to_be_reclaimed():
    def spot(m):
        if m < 100:
            return 25020
        return 24990 + 10 * (m - 100) if m < 105 else 25040

    x = context(spot)
    assert io.scalp_liquidity_sweep(x, 20) == 1
    assert io.scalp_liquidity_sweep(x, 19) == 0


def test_gamma_only_trades_on_expiry_day():
    def spot(m):
        return 25000 if m < 280 else 25000 + 3 * (m - 280)

    st = io.GAMMA[0]
    assert io.run_buy(context(spot, expiry=False), st, F) == []
    t = io.run_buy(context(spot), st, F)[0]
    assert t.side == "long" and t.net_pnl > 0


def test_oi_unwinding_needs_writers_to_cover():
    x = context(lambda m: 24980 if m < 290 else 25020)
    wall = x.d.options[(25000, "C")]
    wall.oi[:] = [9000.0] * N
    k = 290 // io.BAR
    assert io.gamma_oi_unwinding(x, k) == 0
    wall.oi[285:] = [8000.0] * (N - 285)
    assert io.gamma_oi_unwinding(x, k) == 1


def decay(d, rate=0.12):
    for b in d.options.values():
        for a in (b.open, b.high, b.low, b.close):
            a[:] = [p - rate * m for m, p in enumerate(a)]


def test_straddle_is_hedged_and_profits_from_decay():
    x = context(lambda m: 25000)
    decay(x.d)
    for (k, _), b in x.d.options.items():
        if abs(k - 25000) > 50:  # wings are cheaper than the sold strikes
            for a in (b.open, b.high, b.low, b.close):
                a[:] = [p / 4 for p in a]
    t = io.run_sell(x, io.SELLING[0], F)[0]
    assert t.symbol.count("-") == 2 and t.symbol.count("+") == 2
    assert t.net_pnl > 0 and t.reason == "time"


def test_sold_structure_stops_out_on_a_large_move():
    x = context(lambda m: 25000 if m < 60 else 25000 + 5 * (m - 60))
    for (k, _), b in x.d.options.items():
        if abs(k - 25000) > 50:
            for a in (b.open, b.high, b.low, b.close):
                a[:] = [p / 4 for p in a]
    t = io.run_sell(x, io.SELLING[0], F)[0]
    assert t.reason == "stop" and t.net_pnl < 0 and t.exit_index < io.minute(15, 15)


def test_trend_credit_spread_waits_without_a_trend():
    m = io.minute(10, 14)
    assert io._trend_credit(context(lambda m: 25000 + m), m)[0][0][1] == "P"
    assert io._trend_credit(context(lambda m: 25000 - m), m)[0][0][1] == "C"


@pytest.mark.parametrize("st", io.ALL, ids=lambda s: s.name)
def test_every_strategy_runs_and_stays_intraday(st):
    xs = io.build_contexts([day(i, lambda m, i=i: wave(m) + i * (m % 60)) for i in range(20)])
    for t in io.run(xs, st, F):
        assert t.entry_date == t.exit_date
        assert t.planned_loss <= 10_000


def test_the_library_has_what_was_asked_for():
    assert (len(io.BUYING), len(io.SELLING), len(io.GAMMA), len(io.SCALPING)) == (4, 4, 3, 5)
    assert len({s.name for s in io.ALL}) == 16
