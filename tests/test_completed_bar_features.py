import math

import pytest

from akhand_arth.completed_bar_features import completed_bar_regime_features


def make_bars(closes):
    return [
        {"high": close * 1.01, "low": close * 0.99, "close": close}
        for close in closes
    ]


def test_monotonic_rise_has_positive_bias_and_full_strength():
    result = completed_bar_regime_features(make_bars([100, 101, 102, 103]), lookback=3)
    assert result["directional_bias"] == pytest.approx(1.0)
    assert result["trend_strength"] == pytest.approx(1.0)
    assert math.isfinite(result["realized_volatility"])\n    assert result["realized_volatility"] >= 0.0
    assert result["observations"] == 3


def test_monotonic_fall_has_negative_bias():
    result = completed_bar_regime_features(make_bars([103, 102, 101, 100]), lookback=3)
    assert result["directional_bias"] == pytest.approx(-1.0)
    assert result["trend_strength"] == pytest.approx(1.0)


def test_choppy_flat_window_has_zero_directional_features():
    result = completed_bar_regime_features(make_bars([100, 101, 100, 101, 100]), lookback=4)
    assert result["directional_bias"] == pytest.approx(0.0)
    assert result["trend_strength"] == pytest.approx(0.0)
    assert result["realized_volatility"] > 0


def test_uses_only_last_lookback_plus_one_bars():
    bars = make_bars([200, 180, 100, 101, 102, 103])
    result = completed_bar_regime_features(bars, lookback=3)
    expected = completed_bar_regime_features(make_bars([100, 101, 102, 103]), lookback=3)
    assert result == expected


@pytest.mark.parametrize("lookback", [True, 1, 0, -2, 2.5])
def test_rejects_invalid_lookback(lookback):
    with pytest.raises(ValueError):
        completed_bar_regime_features(make_bars([100, 101, 102]), lookback=lookback)


def test_rejects_insufficient_bars():
    with pytest.raises(ValueError, match="not enough"):
        completed_bar_regime_features(make_bars([100, 101]), lookback=2)


@pytest.mark.parametrize(
    "bar",
    [
        {"high": 100, "low": 101, "close": 100.5},
        {"high": 100, "low": 99, "close": 101},
        {"high": 100, "low": 99, "close": 0},
        {"high": math.inf, "low": 99, "close": 99.5},
        {"high": 100, "low": 99, "close": True},
        {"high": 100, "low": 99},
    ],
)
def test_rejects_invalid_ohlc(bar):
    with pytest.raises(ValueError):
        completed_bar_regime_features([bar] * 3, lookback=2)


def test_rejects_non_mapping_bar():
    with pytest.raises(ValueError, match="mapping"):
        completed_bar_regime_features([None, None, None], lookback=2)


def test_rejects_non_sequence_bars():
    with pytest.raises(ValueError, match="sequence"):
        completed_bar_regime_features("not bars", lookback=2)
