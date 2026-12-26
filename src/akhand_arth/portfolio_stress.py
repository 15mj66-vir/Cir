"""Deterministic portfolio stress scenarios from explicit user-supplied shocks.

No market data is fetched and no shock is presented as a forecast or loss cap.
"""
from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True)
class StressScenario:
    name: str
    shocks: Mapping[str, float]


@dataclass(frozen=True)
class ScenarioStressResult:
    scenario: str
    pnl: float
    loss_amount: float
    loss_fraction_of_capital: float
    emergency_threshold_breached: bool
    asset_pnl: Mapping[str, float]


def evaluate_stress_scenarios(
    positions: Mapping[str, float],
    scenarios: tuple[StressScenario, ...],
    *,
    capital: float,
    emergency_drawdown_fraction: float = 0.015,
) -> tuple[ScenarioStressResult, ...]:
    """Apply explicit fractional price shocks to signed position market values.

    Positive market value is long exposure; negative market value is short
    exposure. Every scenario must provide exactly one finite shock per held
    asset. Shock values are simple returns (e.g. -0.05 means -5%).
    """
    if not math.isfinite(capital) or capital <= 0:
        raise ValueError("capital must be finite and positive")
    if (
        not math.isfinite(emergency_drawdown_fraction)
        or not 0 < emergency_drawdown_fraction <= 1
    ):
        raise ValueError("emergency threshold must be within (0, 1]")
    if not positions:
        raise ValueError("at least one position is required")
    for asset, value in positions.items():
        if not asset.strip():
            raise ValueError("asset identifiers cannot be blank")
        if not math.isfinite(value):
            raise ValueError("position market values must be finite")
    names: set[str] = set()
    results: list[ScenarioStressResult] = []
    for scenario in scenarios:
        if not scenario.name.strip() or scenario.name in names:
            raise ValueError("scenario names must be non-blank and unique")
        names.add(scenario.name)
        if set(scenario.shocks) != set(positions):
            raise ValueError(f"{scenario.name}: shocks must cover exactly all held assets")
        asset_pnl: dict[str, float] = {}
        for asset, shock in scenario.shocks.items():
            if not math.isfinite(shock) or shock < -1:
                raise ValueError("shocks must be finite and cannot be below -100%")
            asset_pnl[asset] = positions[asset] * shock
        pnl = sum(asset_pnl.values())
        loss = max(0.0, -pnl)
        loss_fraction = loss / capital
        results.append(
            ScenarioStressResult(
                scenario=scenario.name,
                pnl=pnl,
                loss_amount=loss,
                loss_fraction_of_capital=loss_fraction,
                emergency_threshold_breached=(
                    loss_fraction >= emergency_drawdown_fraction
                ),
                asset_pnl=asset_pnl,
            )
        )
    return tuple(results)
