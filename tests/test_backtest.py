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


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"train": True}, "train must be a positive integer"),
        ({"train": 0}, "train must be a positive integer"),
        ({"test": False}, "test must be a positive integer"),
        ({"test": 0}, "test must be a positive integer"),
        ({"min_trades": True}, "min_trades must be a positive integer"),
        ({"min_trades": 0}, "min_trades must be a positive integer"),
        ({"grid": "not-a-grid"}, "grid must be a non-empty sequence"),
        ({"grid": [{}, None]}, "each grid entry must be a parameter mapping"),
        ({"grid": [{1: "bad"}]}, "parameter names must be non-empty strings"),
        ({"grid": [{"": "bad"}]}, "parameter names must be non-empty strings"),
    ],
)
def test_walk_forward_rejects_invalid_window_and_grid_inputs(costs, overrides, message):
    bars = synthetic.bars(100, 7)
    kwargs = {"train": 60, "test": 20, "min_trades": 5, "grid": [{"atr_mult": 2.0}]}
    kwargs.update(overrides)
    with pytest.raises(ValueError, match=message):
        walk_forward(bars, library()["liquidity-sweep"], kwargs["grid"],
                     BacktestConfig(capital=2e6, costs=costs),
                     kwargs["train"], kwargs["test"], kwargs["min_trades"])


@pytest.mark.parametrize("label_horizon", [-1, True, 1.5])
def test_walk_forward_rejects_invalid_label_horizon(costs, label_horizon):
    with pytest.raises(ValueError, match="label_horizon must be a non-negative integer"):
        walk_forward(
            synthetic.bars(100, 7), library()["liquidity-sweep"], [{"atr_mult": 2.0}],
            BacktestConfig(capital=2e6, costs=costs), 60, 20,
            label_horizon=label_horizon,
        )


@pytest.mark.parametrize("embargo", [-1, True, 1.5])
def test_walk_forward_rejects_invalid_embargo(costs, embargo):
    with pytest.raises(ValueError, match="embargo must be a non-negative integer"):
        walk_forward(
            synthetic.bars(100, 7), library()["liquidity-sweep"], [{"atr_mult": 2.0}],
            BacktestConfig(capital=2e6, costs=costs), 60, 20, embargo=embargo,
        )


@pytest.mark.parametrize(
    ("size", "embargo", "label_horizon"),
    [(91, 20, 10), (90, 20, 10), (61, 0, 0), (109, 20, 10)],
)
def test_walk_forward_rejects_dataset_without_complete_fold(
    costs, size, embargo, label_horizon
):
    with pytest.raises(
        ValueError, match="bars must contain at least one complete training and test window"
    ):
        walk_forward(
            synthetic.bars(size, 7),
            library()["liquidity-sweep"],
            [{"atr_mult": 2.0}],
            BacktestConfig(capital=2e6, costs=costs),
            60,
            20,
            embargo=embargo,
            label_horizon=label_horizon,
        )



def test_walk_forward_accepts_exact_complete_first_test_window(costs):
    bars = synthetic.bars(110, 7)
    _, folds = walk_forward(
        bars,
        library()["liquidity-sweep"],
        [{"atr_mult": 2.0}],
        BacktestConfig(capital=2e6, costs=costs),
        60,
        20,
        min_trades=5,
        embargo=20,
        label_horizon=10,
    )
    assert len(folds) == 1
    assert folds[0]["test_start"] == bars[90].time
    assert folds[0]["test_end"] == bars[109].time


def test_walk_forward_embargo_excludes_immediately_pre_test_bars(costs):
    bars = synthetic.bars(1500, 2)
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    config = BacktestConfig(capital=2e6, costs=costs)
    _, folds = walk_forward(
        bars, library()["liquidity-sweep"], grid, config, 600, 300,
        embargo=20, label_horizon=10,
    )
    assert folds[0]["train_start"] == bars[0].time
    assert folds[0]["train_end"] == bars[599].time
    assert folds[0]["test_start"] == bars[630].time
    assert folds[0]["embargo_bars"] == 20
    assert folds[0]["purged_label_bars"] == 10
    assert all(f["train_end"] < f["test_start"] for f in folds)


def test_regimes():
    assert classify_regime(synthetic.bars(60, 1, 0.02, 0.005)) is Regime.UP
    assert classify_regime(synthetic.bars(60, 1, -0.02, 0.005)) is Regime.DOWN
    assert classify_regime(flat(60)) is Regime.RANGE
    assert classify_regime(flat(5)) is Regime.UNKNOWN

def test_walk_forward_first_fold_is_independent_of_later_market_data(costs):
    bars = synthetic.bars(1500, 2)
    # The first test fold spans bars 630–929; mutate only strictly later bars.
    changed_suffix = synthetic.bars(570, 99, price=500)
    altered = bars[:930] + [
        changed.model_copy(update={"time": bars[index].time})
        for index, changed in enumerate(changed_suffix, start=930)
    ]
    grid = [{"atr_mult": 1.5}, {"atr_mult": 3.0}]
    config = BacktestConfig(capital=2e6, costs=costs)

    _, original_folds = walk_forward(
        bars,
        library()["liquidity-sweep"],
        grid,
        config,
        600,
        300,
        embargo=20,
        label_horizon=10,
    )
    _, altered_folds = walk_forward(
        altered,
        library()["liquidity-sweep"],
        grid,
        config,
        600,
        300,
        embargo=20,
        label_horizon=10,
    )

    assert original_folds[0] == altered_folds[0]
    assert original_folds[0]["train_end"] == bars[599].time
    assert original_folds[0]["purged_label_bars"] == 10
    assert original_folds[0]["embargo_bars"] == 20


def test_walk_forward_marks_partial_final_test_window(costs):
    bars = synthetic.bars(125, 11)
    _, folds = walk_forward(
        bars,
        library()["liquidity-sweep"],
        [{"atr_mult": 2.0}],
        BacktestConfig(capital=2e6, costs=costs),
        60,
        20,
        min_trades=1,
    )
    assert [fold["test_bars"] for fold in folds] == [20, 20, 20, 5]
    assert [fold["test_window_complete"] for fold in folds] == [True, True, True, False]


@pytest.mark.parametrize("order", ["duplicate", "descending"])
def test_walk_forward_rejects_non_chronological_bar_timestamps(costs, order):
    bars = synthetic.bars(110, 17)
    if order == "duplicate":
        bars[70] = bars[69].model_copy()
    else:
        bars[70], bars[71] = bars[71], bars[70]

    with pytest.raises(
        ValueError, match="bars must be strictly chronological with unique timestamps"
    ):
        walk_forward(
            bars,
            library()["liquidity-sweep"],
            [{"atr_mult": 2.0}],
            BacktestConfig(capital=2e6, costs=costs),
            60,
            20,
            min_trades=1,
        )


def test_walk_forward_rejects_incomparable_bar_timestamps(costs):
    bars = synthetic.bars(110, 17)
    bars[70] = bars[70].model_copy(update={"time": bars[70].time.replace(tzinfo=None)})

    with pytest.raises(ValueError, match="bars must have mutually comparable timestamps"):
        walk_forward(
            bars,
            library()["liquidity-sweep"],
            [{"atr_mult": 2.0}],
            BacktestConfig(capital=2e6, costs=costs),
            60,
            20,
            min_trades=1,
        )
