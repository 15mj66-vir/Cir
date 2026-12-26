import pytest

from akhand_arth import synthetic
from akhand_arth.backtest import BacktestConfig, run_backtest, walk_forward
from akhand_arth.bars import Bar
from akhand_arth.contracts import Side
from akhand_arth.indicators import Regime, classify_regime
from akhand_arth.strategies import Signal, Strategy, library


def always(side=Side.BUY, distance=2.0):
    signal = Signal(side=side, stop_distance=distance, reason="t")
    return Strategy("always", "1", 20, lambda bars: signal)


def flat(n, price=100.0):
    return [Bar(time=b.time, open=price, high=price + 1, low=price - 1, close=price, volume=1)
            for b in synthetic.bars(n)]


def test_next_open_fill_and_planned_stop_loss(free):
    bars = flat(22)
    bars[21] = bars[21].model_copy(update={"open": 99, "low": 90, "close": 91})
    t = run_backtest(bars, always(), BacktestConfig(capital=2e6, costs=free)).trades[0]
    assert (t.entry_time, t.entry, t.exit) == (bars[20].time, 100, 98)
    assert t.net_pnl == pytest.approx(-10_000) and t.r_multiple == pytest.approx(-1)


def test_gap_fills_at_open_so_loss_can_exceed_plan(free):
    bars = flat(22)
    bars[21] = Bar(time=bars[21].time, open=90, high=91, low=89, close=90, volume=1)
    t = run_backtest(bars, always(), BacktestConfig(capital=2e6, costs=free)).trades[0]
    assert t.exit == 90 and t.r_multiple == pytest.approx(-5)


@pytest.mark.parametrize("side", list(Side))
def test_costed_stop_never_loses_more_than_planned_without_gap(costs, side):
    bars = flat(22)
    bars[21] = bars[21].model_copy(update={"high": 110, "low": 90})
    t = run_backtest(bars, always(side), BacktestConfig(capital=2e6, costs=costs)).trades[0]
    assert t.reason == "stop" and -1.0001 <= t.r_multiple < -0.95


@pytest.mark.parametrize("name", sorted(library()))
def test_no_look_ahead(costs, name):
    bars, cut = synthetic.bars(900, 5), 600
    config, strategy = BacktestConfig(capital=2e6, costs=costs), library()[name]()
    full = run_backtest(bars, strategy, config).trades
    altered = bars[:cut] + synthetic.bars(900, 99, price=500)[cut:]
    other = run_backtest(altered, strategy, config).trades
    before = [t for t in full if t.exit_time < bars[cut].time]
    assert before and before == other[: len(before)]


def test_random_walk_shows_no_free_money(costs):
    config = BacktestConfig(capital=2e6, costs=costs)
    for name, factory in library().items():
        r = [t.r_multiple for seed in range(6)
             for t in run_backtest(synthetic.bars(1500, seed), factory(), config).trades]
        assert len(r) > 30, name
        assert sum(r) / len(r) < 0.25, name


def test_walk_forward_trades_only_unseen_bars(costs):
    bars = synthetic.bars(1500, 2)
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    config = BacktestConfig(capital=2e6, costs=costs)
    result, folds = walk_forward(bars, library()["liquidity-sweep"], grid, config, 600, 300)
    assert [f["test_start"] for f in folds] == [bars[i].time for i in (600, 900, 1200)]
    assert result.trades and all(t.entry_time > bars[600].time for t in result.trades)
    assert len(result.trades) == sum(f["trades"] for f in folds)


def test_regimes():
    assert classify_regime(synthetic.bars(60, 1, 0.02, 0.005)) is Regime.UP
    assert classify_regime(synthetic.bars(60, 1, -0.02, 0.005)) is Regime.DOWN
    assert classify_regime(flat(60)) is Regime.RANGE
    assert classify_regime(flat(5)) is Regime.UNKNOWN


def test_walk_forward_parameter_selection_ignores_future_test_data(costs):
    """Mutating data after a fold's training window cannot change its selection."""
    bars = synthetic.bars(1500, 17)
    config = BacktestConfig(capital=2e6, costs=costs)
    factory = library()["liquidity-sweep"]
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]

    _, baseline = walk_forward(bars, factory, grid, config, 600, 300)
    future_changed = bars[:900] + synthetic.bars(1500, 99, price=500)[900:]
    _, altered = walk_forward(future_changed, factory, grid, config, 600, 300)

    assert len(baseline) >= 2 and len(altered) >= 2
    for fold in range(2):
        assert altered[fold]["params"] == baseline[fold]["params"]
        assert altered[fold]["train_r"] == baseline[fold]["train_r"]


def test_walk_forward_purge_excludes_training_tail(costs):
    bars = synthetic.bars(1500, 23)
    config = BacktestConfig(capital=2e6, costs=costs)
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    _, folds = walk_forward(
        bars, library()["liquidity-sweep"], grid, config, 600, 300,
        purge_bars=12,
    )
    assert folds[0]["train_start_index"] == 0
    assert folds[0]["train_end_index"] == 588
    assert folds[0]["test_end_index"] == 900


def test_walk_forward_embargo_skips_between_test_folds(costs):
    bars = synthetic.bars(1500, 29)
    config = BacktestConfig(capital=2e6, costs=costs)
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    _, folds = walk_forward(
        bars, library()["liquidity-sweep"], grid, config, 600, 300,
        embargo_bars=7,
    )
    assert [f["test_start"] for f in folds] == [bars[i].time for i in (600, 907, 1214)]


@pytest.mark.parametrize("kwargs", [
    {"purge_bars": -1}, {"embargo_bars": -1}, {"purge_bars": 600},
])
def test_walk_forward_rejects_invalid_purge_and_embargo(costs, kwargs):
    with pytest.raises(ValueError):
        walk_forward(
            synthetic.bars(1500, 31), library()["liquidity-sweep"],
            [{"atr_mult": 1.5}], BacktestConfig(capital=2e6, costs=costs),
            600, 300, **kwargs,
        )


def test_walk_forward_purge_and_embargo_boundaries_hold_for_every_fold(costs):
    bars = synthetic.bars(1800, 37)
    config = BacktestConfig(capital=2e6, costs=costs)
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    train, test, purge, embargo = 600, 250, 17, 11

    _, folds = walk_forward(
        bars, library()["liquidity-sweep"], grid, config, train, test,
        purge_bars=purge, embargo_bars=embargo,
    )

    assert len(folds) >= 3
    for index, fold in enumerate(folds):
        start = train + index * (test + embargo)
        expected_end = min(start + test, len(bars))
        assert fold["train_start_index"] == start - train
        assert fold["train_end_index"] == start - purge
        assert fold["test_end_index"] == expected_end
        assert fold["train_end_index"] < start
        if index:
            assert fold["test_start"] == bars[start].time
            assert start == folds[index - 1]["test_end_index"] + embargo
