"""Two-axis market regime classification from caller-validated features.

Trend and volatility are kept separate so high-volatility bullish and bearish
markets are not collapsed into a single mutually exclusive label.
"""
from __future__ import annotations

import math
from enum import StrEnum
from typing import Any


class TrendState(StrEnum):
    BULLISH = "bullish"
    BEARISH = "bearish"
    SIDEWAYS = "sideways"
    UNKNOWN = "unknown"


class VolatilityState(StrEnum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    UNKNOWN = "unknown"


def classify_market_regime(
    *,
    directional_bias: float | None,
    trend_strength: float | None,
    realized_volatility: float | None,
    observations: int,
    min_observations: int = 20,
    trend_threshold: float = 0.25,
    high_volatility_threshold: float = 0.03,
    low_volatility_threshold: float = 0.01,
) -> dict[str, Any]:
    """Classify caller-supplied normalized trend and volatility features.

    directional_bias must be within [-1, 1], trend_strength within [0, 1],
    and realized_volatility is a non-negative decimal for the caller's
    explicitly chosen measurement horizon. Thresholds are caller-supplied
    calibration parameters, not universal market constants.
    """
    if isinstance(observations, bool) or not isinstance(observations, int) or observations < 0:
        raise ValueError("observations must be a non-negative integer")
    if (
        isinstance(min_observations, bool)
        or not isinstance(min_observations, int)
        or min_observations <= 0
    ):
        raise ValueError("min_observations must be a positive integer")

    for name, value, lower, upper in (
        ("trend_threshold", trend_threshold, 0.0, 1.0),
        ("high_volatility_threshold", high_volatility_threshold, 0.0, None),
        ("low_volatility_threshold", low_volatility_threshold, 0.0, None),
    ):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be numeric")
        if not math.isfinite(value) or value < lower or (upper is not None and value > upper):
            raise ValueError(f"{name} is outside its valid range")
    if low_volatility_threshold >= high_volatility_threshold:
        raise ValueError("low volatility threshold must be below high volatility threshold")

    def optional_number(name: str, value: float | None) -> float | None:
        if value is None:
            return None
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{name} must be numeric or None")
        if not math.isfinite(value):
            raise ValueError(f"{name} must be finite")
        return float(value)

    bias = optional_number("directional_bias", directional_bias)
    strength = optional_number("trend_strength", trend_strength)
    volatility = optional_number("realized_volatility", realized_volatility)
    if bias is not None and not -1.0 <= bias <= 1.0:
        raise ValueError("directional_bias must be within [-1, 1]")
    if strength is not None and not 0.0 <= strength <= 1.0:
        raise ValueError("trend_strength must be within [0, 1]")
    if volatility is not None and volatility < 0.0:
        raise ValueError("realized_volatility must be non-negative")

    enough_data = observations >= min_observations
    trend = TrendState.UNKNOWN
    if enough_data and bias is not None and strength is not None:
        if strength < trend_threshold:
            trend = TrendState.SIDEWAYS
        elif bias > 0:
            trend = TrendState.BULLISH
        elif bias < 0:
            trend = TrendState.BEARISH
        else:
            trend = TrendState.SIDEWAYS

    vol_state = VolatilityState.UNKNOWN
    if enough_data and volatility is not None:
        if volatility >= high_volatility_threshold:
            vol_state = VolatilityState.HIGH
        elif volatility <= low_volatility_threshold:
            vol_state = VolatilityState.LOW
        else:
            vol_state = VolatilityState.NORMAL

    return {
        "trend_state": trend.value,
        "volatility_state": vol_state.value,
        "observations": observations,
        "min_observations": min_observations,
        "is_classified": trend is not TrendState.UNKNOWN
        and vol_state is not VolatilityState.UNKNOWN,
        "thresholds": {
            "trend_strength": trend_threshold,
            "high_volatility": high_volatility_threshold,
            "low_volatility": low_volatility_threshold,
        },
        "promotion_decision": "not_provided",
    }
