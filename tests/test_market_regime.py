import pytest

from akhand_arth.market_regime import classify_market_regime


def classify(bias, strength, volatility, observations=30, **kwargs):
    return classify_market_regime(
        directional_bias=bias,
        trend_strength=strength,
        realized_volatility=volatility,
        observations=observations,
        **kwargs,
    )


@pytest.mark.parametrize(
    "bias,strength,expected",
    [
        (0.7, 0.8, "bullish"),
        (-0.7, 0.8, "bearish"),
        (0.2, 0.1, "sideways"),
        (0.0, 0.8, "sideways"),
    ],
)
def test_classifies_trend_axis(bias, strength, expected):
    result = classify(bias, strength, 0.02)

    assert result["trend_state"] == expected
    assert result["is_classified"] is True


@pytest.mark.parametrize(
    "volatility,expected",
    [(0.005, "low"), (0.02, "normal"), (0.03, "high"), (0.08, "high")],
)
def test_classifies_volatility_axis(volatility, expected):
    result = classify(0.5, 0.8, volatility)

    assert result["volatility_state"] == expected


def test_keeps_trend_and_volatility_as_independent_axes():
    result = classify(-0.8, 0.9, 0.08)

    assert result["trend_state"] == "bearish"
    assert result["volatility_state"] == "high"


def test_insufficient_observations_fail_to_unknown_without_guessing():
    result = classify(0.9, 0.9, 0.001, observations=19)

    assert result["trend_state"] == "unknown"
    assert result["volatility_state"] == "unknown"
    assert result["is_classified"] is False


def test_missing_feature_only_makes_its_own_axis_unknown():
    result = classify(None, None, 0.02)

    assert result["trend_state"] == "unknown"
    assert result["volatility_state"] == "normal"
    assert result["is_classified"] is False


def test_custom_thresholds_are_applied_and_returned():
    result = classify(
        0.3,
        0.4,
        0.04,
        trend_threshold=0.5,
        high_volatility_threshold=0.05,
        low_volatility_threshold=0.005,
    )

    assert result["trend_state"] == "sideways"
    assert result["volatility_state"] == "normal"
    assert result["thresholds"]["trend_strength"] == 0.5


@pytest.mark.parametrize(
    "kwargs,message",
    [
        ({"observations": -1}, "observations must be a non-negative integer"),
        ({"observations": True}, "observations must be a non-negative integer"),
        ({"min_observations": 0}, "min_observations must be a positive integer"),
        ({"trend_threshold": 1.1}, "trend_threshold is outside its valid range"),
        ({"high_volatility_threshold": float("nan")},
         "high_volatility_threshold is outside its valid range"),
        ({"low_volatility_threshold": 0.03, "high_volatility_threshold": 0.02},
         "low volatility threshold must be below high volatility threshold"),
        ({"directional_bias": 1.1}, "directional_bias must be within"),
        ({"trend_strength": -0.1}, "trend_strength must be within"),
        ({"realized_volatility": -0.1}, "realized_volatility must be non-negative"),
        ({"directional_bias": float("inf")}, "directional_bias must be finite"),
    ],
)
def test_rejects_invalid_inputs(kwargs, message):
    base = {
        "directional_bias": 0.5,
        "trend_strength": 0.5,
        "realized_volatility": 0.02,
        "observations": 30,
    }
    base.update(kwargs)
    with pytest.raises(ValueError, match=message):
        classify_market_regime(**base)
