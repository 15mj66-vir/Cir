"""Validated, conservative configuration for the paper portfolio engine."""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PortfolioEngineConfig:
    capital_inr: float = 2_000_000.0
    historical_frequency: str = "daily"
    execution_mode: str = "paper"
    options_risk: str = "full"
    approval_required: bool = True
    normal_planned_risk_fraction: float = 0.005
    exceptional_planned_risk_fraction: float = 0.01
    emergency_loss_trigger_fraction: float = 0.015
    minimum_observations: int = 60
    rolling_windows: tuple[int, ...] = (5, 20, 60, 120, 250)
    annualization_days: int = 252

    def __post_init__(self) -> None:
        if self.capital_inr <= 0:
            raise ValueError("capital_inr must be positive")
        if self.historical_frequency != "daily":
            raise ValueError("this milestone supports daily historical frequency only")
        if self.execution_mode != "paper":
            raise ValueError("live execution is not supported by this portfolio milestone")
        if self.options_risk != "full":
            raise ValueError("this project configuration requires full options risk coverage")
        if not self.approval_required:
            raise ValueError("YES/NO approval must remain mandatory")
        valid_risk = (
            0 < self.normal_planned_risk_fraction
            <= self.exceptional_planned_risk_fraction
            < self.emergency_loss_trigger_fraction
            < 1
        )
        if not valid_risk:
            raise ValueError(\n                "risk fractions must satisfy normal <= exceptional < emergency < 1"\n            )
        if self.minimum_observations < 2:
            raise ValueError("minimum_observations must be at least 2")
        if not self.rolling_windows or any(w < 2 for w in self.rolling_windows):
            raise ValueError("rolling windows must contain values >= 2")
        if self.annualization_days <= 0:
            raise ValueError("annualization_days must be positive")

    @property
    def normal_planned_risk_inr(self) -> float:
        return self.capital_inr * self.normal_planned_risk_fraction

    @property
    def exceptional_planned_risk_inr(self) -> float:
        return self.capital_inr * self.exceptional_planned_risk_fraction

    @property
    def emergency_trigger_inr(self) -> float:
        return self.capital_inr * self.emergency_loss_trigger_fraction
