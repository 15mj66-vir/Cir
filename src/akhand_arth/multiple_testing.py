"""Multiple-testing utilities for open-ended strategy research.

Adjusted p-values are descriptive controls, not proof of an investable edge.
"""
from __future__ import annotations

import math
from collections.abc import Sequence


def benjamini_hochberg(p_values: Sequence[float]) -> tuple[float, ...]:
    """Return BH-adjusted p-values in input order, without a candidate-count cap."""
    values = tuple(p_values)
    if not values:
        return ()
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError("p-values must be numeric")
        if not math.isfinite(value) or not 0.0 <= value <= 1.0:
            raise ValueError("p-values must be finite and within [0, 1]")

    count = len(values)
    ordered = sorted(enumerate(values), key=lambda item: (item[1], item[0]))
    adjusted = [1.0] * count
    running = 1.0
    for rank_index in range(count - 1, -1, -1):
        original_index, p_value = ordered[rank_index]
        rank = rank_index + 1
        running = min(running, p_value * count / rank)
        adjusted[original_index] = min(1.0, running)
    return tuple(adjusted)
