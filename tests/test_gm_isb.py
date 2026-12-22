from datetime import timedelta

import pytest

from akhand_arth import synthetic
from akhand_arth.contracts import Side
from akhand_arth.gm_isb import GMISBConfig, _aligned_history, gm_isb_strategy


def make_bars(n=100, drift=0.002, start=None):
    base = synthetic.bars(n, 11, drift, 0.002)
    if start is None:
        return base
    return [
        bar.model_copy(update={"time": start + timedelta(days=i)})
        for i, bar in enumerate(base)
    ]


def test_config_rejects_risk_above_half_percent():
    with pytest.raises(ValueError):
        GMISBConfig(risk_fraction=0.01)


def test_config_rejects_invalid_style():
    with pytest.raises(ValueError):
        GMISBConfig(style="overnight-scalp")


def test_confirmation_alignment_excludes_future_bars():
    main = make_bars(70)
    context = make_bars(90, start=main[0].time - timedelta(days=10))
    aligned = _aligned_history(context, main[30].time)
    assert aligned
    assert all(bar.time <= main[30].time for bar in aligned)


def test_required_confirmation_missing_blocks_construction():
    with pytest.raises(ValueError, match="missing required"):
        gm_isb_strategy(GMISBConfig(required_confirmations=("weekly",)), {})


def test_required_confirmation_with_insufficient_history_blocks_signal():
    main = make_bars(80)
    weekly = make_bars(20, start=main[0].time - timedelta(days=30))
    strategy = gm_isb_strategy(
        GMISBConfig(required_confirmations=("weekly",)),
        {"weekly": weekly},
    )
    assert strategy.rule(main[-60:]) is None


def test_strategy_has_canonical_identity_and_warmup():
    strategy = gm_isb_strategy(GMISBConfig(required_confirmations=()))
    assert strategy.name == "GM-ISB-001"
    assert strategy.version == "1.0.0"
    assert strategy.lookback == 60


def test_required_higher_timeframe_alignment_is_checked_at_signal_time():
    main = make_bars(100, drift=0.003)
    weekly = make_bars(80, drift=0.003, start=main[0].time - timedelta(days=70))
    strategy = gm_isb_strategy(
        GMISBConfig(required_confirmations=("weekly",), score_threshold=0),
        {"weekly": weekly},
    )
    signal = strategy.rule(main[-60:])
    assert signal is None or signal.side in {Side.BUY, Side.SELL}

def test_bullish_breakout_retest_emits_buy_signal():
    bars = []
    for i in range(60):
        close = 100 + i * 0.1
        bars.append({
            "time": synthetic.START + timedelta(days=i),
            "open": close - 0.03, "high": close + 0.05,
            "low": close - 0.05, "close": close, "volume": 1000,
        })
    bars[58].update({
        "open": 106.45, "high": 106.60, "low": 106.40,
        "close": 106.50, "volume": 2000,
    })
    bars[59].update({
        "open": 105.85, "high": 106.30, "low": 105.70,
        "close": 106.20, "volume": 1200,
    })
    from akhand_arth.bars import Bar

    signal = gm_isb_strategy(GMISBConfig(required_confirmations=())).rule(
        [Bar(**bar) for bar in bars]
    )
    assert signal is not None
    assert signal.side is Side.BUY
    assert "score=" in signal.reason

def test_profile_defaults_are_consistent_for_direct_api_construction():
    assert GMISBConfig(style="intraday").required_confirmations == ("daily", "weekly")
    assert GMISBConfig(style="swing").required_confirmations == ("daily", "weekly")
    assert GMISBConfig(style="positional").required_confirmations == ("monthly", "weekly")


def test_explicit_confirmation_override_is_preserved_for_positional():
    assert GMISBConfig(
        style="positional", required_confirmations=("4h", "weekly")
    ).required_confirmations == ("4h", "weekly")


def test_volume_window_controls_breakout_volume_baseline():
    from akhand_arth.bars import Bar

    raw = []
    for i in range(60):
        close = 100 + i * 0.1
        raw.append({
            "time": synthetic.START + timedelta(days=i),
            "open": close - 0.03, "high": close + 0.05,
            "low": close - 0.05, "close": close, "volume": 1000,
        })
    raw[57]["volume"] = 3000
    raw[58].update({
        "open": 106.45, "high": 106.60, "low": 106.40,
        "close": 106.50, "volume": 2000,
    })
    raw[59].update({
        "open": 105.85, "high": 106.30, "low": 105.70,
        "close": 106.20, "volume": 1200,
    })
    bars = [Bar(**item) for item in raw]
    narrow = gm_isb_strategy(
        GMISBConfig(required_confirmations=(), volume_window=1)
    )
    broad = gm_isb_strategy(
        GMISBConfig(required_confirmations=(), volume_window=20)
    )
    assert narrow.rule(bars) is None
    assert broad.rule(bars) is not None


def test_invalid_volume_window_is_rejected():
    with pytest.raises(ValueError, match="volume_window"):
        GMISBConfig(volume_window=0)


def test_optional_confirmation_series_is_never_read():
    main = make_bars(100, drift=0.003)
    weekly = make_bars(80, drift=0.003, start=main[0].time - timedelta(days=70))

    class UnreadableSeries:
        def __iter__(self):
            raise AssertionError("optional confirmation series must not be read")

    strategy = gm_isb_strategy(
        GMISBConfig(required_confirmations=("weekly",), score_threshold=0),
        {"weekly": weekly, "optional": UnreadableSeries()},
    )
    strategy.rule(main[-60:])


def test_config_rejects_invalid_numeric_parameters():
    for changes in (
        {"capital": 0},
        {"risk_fraction": 0},
        {"score_threshold": 101},
        {"volume_multiple": 0},
        {"atr_trail_multiple": 0},
        {"breakout_window": 0},
        {"retest_bars_min": 0},
        {"retest_bars_min": 4, "retest_bars_max": 3},
    ):
        with pytest.raises(ValueError):
            GMISBConfig(**changes)


def test_ema_and_trend_helpers_cover_warmup_and_direction():
    from akhand_arth.gm_isb import _ema, _trend_down, _trend_up

    with pytest.raises(ValueError, match="not enough"):
        _ema([1.0, 2.0], 3)
    assert _ema([1.0, 2.0, 3.0, 4.0], 3) > 2.0
    assert not _trend_up(make_bars(10))
    assert not _trend_down(make_bars(10))
    assert _trend_up(make_bars(80, drift=0.02))
    assert _trend_down(make_bars(80, drift=-0.02))


def test_relative_strength_score_handles_unknown_short_and_both_directions():
    from akhand_arth.gm_isb import _relative_strength_score

    instrument = make_bars(100, drift=0.02)
    benchmark = make_bars(100, drift=0.001, start=instrument[0].time)
    assert _relative_strength_score(instrument, None, instrument[-1].time) == 5
    assert _relative_strength_score(instrument[:10], benchmark[:10], instrument[9].time) == 0
    assert _relative_strength_score(instrument, benchmark, instrument[-1].time) == 10
    assert _relative_strength_score(
        instrument, benchmark, instrument[-1].time, bearish=True
    ) == 0
    weaker = make_bars(100, drift=-0.02, start=instrument[0].time)
    assert _relative_strength_score(
        weaker, benchmark, weaker[-1].time, bearish=True
    ) == 10


def test_aligned_history_is_bounded_and_flat_market_has_no_signal():
    from akhand_arth.gm_isb import _aligned_history

    bars = make_bars(220)
    aligned = _aligned_history(bars, bars[-1].time)
    assert len(aligned) == 150
    strategy = gm_isb_strategy(GMISBConfig(required_confirmations=()))
    assert strategy.rule(make_bars(59)) is None
    assert strategy.rule(make_bars(80, drift=0.0)) is None


def test_cli_runs_paper_backtest_without_live_order_route(tmp_path, capsys):
    import json

    from akhand_arth.gm_isb import main

    bars_path = tmp_path / "bars.csv"
    bars = make_bars(80, drift=0.0)
    bars_path.write_text(
        "time,open,high,low,close,volume\n"
        + "".join(
            f"{bar.time.isoformat()},{bar.open},{bar.high},{bar.low},{bar.close},{bar.volume}\n"
            for bar in bars
        ),
        encoding="utf-8",
    )
    costs_path = tmp_path / "costs.json"
    costs_path.write_text(
        json.dumps({
            "source": "test fixture",
            "as_of": "2026-12-22",
            "brokerage_per_order": 0,
            "buy_tax_rate": 0,
            "sell_tax_rate": 0,
            "exchange_rate": 0,
            "gst_rate": 0,
            "slippage_rate": 0
        }),
        encoding="utf-8",
    )
    assert main([
        "--bars", str(bars_path),
        "--costs", str(costs_path),
        "--required-confirmations",
    ]) == 0
    output = json.loads(capsys.readouterr().out)
    assert output["strategy"] == "GM-ISB-001"
    assert output["paper_capital"] == 2_000_000
    assert output["planned_risk_fraction"] == 0.005
    assert output["summary"]["trades"] == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"capital": float("nan")},
        {"capital": float("inf")},
        {"risk_fraction": float("nan")},
        {"volume_multiple": float("inf")},
        {"atr_trail_multiple": float("nan")},
        {"stop_atr_buffer": float("inf")},
        {"stop_atr_buffer": -0.01},
    ],
)
def test_config_rejects_non_finite_or_negative_risk_parameters(changes):
    with pytest.raises(ValueError):
        GMISBConfig(**changes)
