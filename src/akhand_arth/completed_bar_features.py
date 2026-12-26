"""Leakage-aware feature extraction from caller-supplied completed OHLC bars.

The caller must provide bars in chronological order and only after each bar is
complete. This module never fetches data or inspects a future bar.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any


def completed_bar_regime_features(
    bars: Sequence[Mapping[str, Any]], *, lookback: int = 20
) -> dict[str, float | int | str]:
    """Calculate directional bias, trend efficiency, and realized volatility.

    Uses the final lookback + 1 completed bars to create lookback close-to-close
    log returns. Volatility is the sample standard deviation of those per-bar
    log returns (not annualized). Directional bias is signed net close movement
    divided by total absolute close movement; trend strength is its absolute
    value. Flat windows return zero bias and strength.

    Input rows must contain numeric high, low, and close fields. Chronological
    order and bar completion are caller responsibilities.
    """
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 2:
        raise ValueError("lookback must be an integer of at least 2")
    if isinstance(bars, (str, bytes)) or not isinstance(bars, Sequence):
        raise ValueError("bars must be a sequence of OHLC mappings")
    if len(bars) < lookback + 1:
        raise ValueError("not enough completed bars for the requested lookback")

    window = bars[-(lookback + 1):]
    closes: list[float] = []
    for index, bar in enumerate(window):
        if not isinstance(bar, Mapping):
            raise ValueError(f"bar {index} must be a mapping")
        values: dict[str, float] = {}
        for field in ("high", "low", "close"):
            value = bar.get(field)
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise ValueError(f"bar {index} {field} must be numeric")
            if not math.isfinite(value):
                raise ValueError(f"bar {index} {field} must be finite")
            values[field] = float(value)
        if values["low"] > values["high"]:
            raise ValueError(f"bar {index} low cannot exceed high")
        if not values["low"] <= values["close"] <= values["high"]:
            raise ValueError(f"bar {index} close must be within low and high")
        if values["close"] <= 0:
            raise ValueError(f"bar {index} close must be positive for log returns")
        closes.append(values["close"])

    returns = [
        math.log(current / previous)
        for previous, current in zip(closes, closes[1:], strict=False)
    ]
    total_abs_movement = sum(abs(value) for value in returns)
    net_movement = sum(returns)
    directional_bias = net_movement / total_abs_movement if total_abs_movement else 0.0
    trend_strength = abs(directional_bias)
    mean_return = sum(returns) / len(returns)
    variance = sum((value - mean_return) ** 2 for value in returns) / (len(returns) - 1)
    realized_volatility = math.sqrt(variance)

    return {
        "directional_bias": directional_bias,
        "trend_strength": trend_strength,
        "realized_volatility": realized_volatility,
        "observations": len(returns),
        "lookback_bars": lookback,
        "volatility_basis": "sample_std_close_to_close_log_return_per_bar",
        "data_basis": "caller_supplied_completed_bars",
    }
