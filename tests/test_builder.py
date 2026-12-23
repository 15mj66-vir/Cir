from pathlib import Path

import pytest
from pydantic import ValidationError

from akhand_arth import synthetic
from akhand_arth.backtest import BacktestConfig, run_backtest
from akhand_arth.builder import Condition, Operand, StrategySpec, build
from akhand_arth.cli import main
from akhand_arth.contracts import Side

EXAMPLE = Path(__file__).parents[1] / "config" / "strategy.example.json"
CLOSE = {"field": "close"}


def spec(**changes):
    up = {"left": CLOSE, "op": ">", "right": {"field": "close", "offset": 1}}
    return StrategySpec(**{"name": "t", "version": "1", "long": [up]} | changes)


def test_operands_by_hand():
    bars = synthetic.bars(30)
    prior_high = Operand(field="high", agg="max", length=5, offset=1)
    assert prior_high.value(bars) == max(b.high for b in bars[-6:-1])
    mean = Operand(field="close", agg="mean", length=3, multiply=2)
    assert mean.value(bars) == pytest.approx(sum(b.close for b in bars[-3:]) / 3 * 2)
    assert Operand(constant=5).value(bars) == 5


@pytest.mark.parametrize(
    "bad",
    [
        {"stop_percent": 2},
        {"target": 5},
        {"risk": 0.02},
        {"long": []},
        {"atr_mult": 0},
    ],
)
def test_fixed_percent_rules_and_empty_specs_are_rejected(bad):
    with pytest.raises(ValidationError):
        spec(**bad)


@pytest.mark.parametrize(
    "bad",
    [
        {},
        {"field": "close", "constant": 1},
        {"field": "close", "length": 5},
        {"constant": float("nan")},
    ],
)
def test_bad_operands(bad):
    with pytest.raises(ValidationError):
        Operand(**bad)


def test_contradiction_gives_no_signal():
    always = Condition(left=Operand(constant=2), op=">", right=Operand(constant=1))
    bars = synthetic.bars(30)
    both = build(spec(long=[always], short=[always]))
    assert both.rule(bars) is None
    assert build(spec(long=[always])).rule(bars).side is Side.BUY


def test_example_has_no_look_ahead(costs):
    strategy = build(StrategySpec.model_validate_json(EXAMPLE.read_text()))
    bars, cut = synthetic.bars(1200, 4), 800
    config = BacktestConfig(capital=2e6, costs=costs)
    full = run_backtest(bars, strategy, config).trades
    changed = bars[:cut] + synthetic.bars(1200, 9, price=500)[cut:]
    before = [t for t in full if t.exit_time < bars[cut].time]
    assert before and before == run_backtest(changed, strategy, config).trades[: len(before)]


def test_command_line_accepts_a_spec(tmp_path, capsys):
    path = tmp_path / "bars.csv"
    rows = [
        f"{b.time.isoformat()},{b.open},{b.high},{b.low},{b.close},{b.volume}"
        for b in synthetic.bars(600)
    ]
    path.write_text("time,open,high,low,close,volume\n" + "\n".join(rows))
    main(
        [
            "backtest",
            "--bars",
            str(path),
            "--costs",
            str(EXAMPLE.parent / "costs.example.json"),
            "--spec",
            str(EXAMPLE),
            "--walk-forward",
            "300",
            "100",
        ]
    )
    assert "20-bar breakout" in capsys.readouterr().out
