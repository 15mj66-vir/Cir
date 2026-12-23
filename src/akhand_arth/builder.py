"""Build a strategy from plain JSON, without writing Python.

A spec has long and/or short conditions, all of which must hold on a closed bar. The stop is
always an ATR multiple: fixed-percent stops, targets and risk settings are not accepted.
"""

from __future__ import annotations

from collections.abc import Sequence
from statistics import fmean
from typing import Literal

from pydantic import Field, model_validator

from .bars import Bar
from .contracts import Contract, Side
from .indicators import Regime, atr, classify_regime
from .strategies import Signal, Strategy

REGIME_BARS = 21
ATR_BARS = 15


class Operand(Contract):
    """Example: {"field": "high", "agg": "max", "length": 20, "offset": 1} = prior 20-bar high."""

    field: Literal["open", "high", "low", "close", "volume"] | None = None
    agg: Literal["last", "mean", "max", "min"] = "last"
    length: int = Field(default=1, ge=1, le=500)
    offset: int = Field(default=0, ge=0, le=500, description="0 is the bar that just closed")
    multiply: float = 1.0
    constant: float | None = None

    @model_validator(mode="after")
    def one_source(self) -> Operand:
        if (self.field is None) == (self.constant is None):
            raise ValueError("give either a field or a constant")
        if self.agg == "last" and self.length != 1:
            raise ValueError("length needs agg mean, max or min")
        return self

    @property
    def bars_needed(self) -> int:
        return self.length + self.offset

    def value(self, bars: Sequence[Bar]) -> float:
        if self.field is None:
            return (self.constant or 0.0) * self.multiply
        end = len(bars) - self.offset
        values = [getattr(b, self.field) for b in bars[end - self.length : end]]
        pick = {"last": lambda v: v[-1], "mean": fmean, "max": max, "min": min}[self.agg]
        return pick(values) * self.multiply


class Condition(Contract):
    left: Operand
    op: Literal[">", ">=", "<", "<="]
    right: Operand

    def holds(self, bars: Sequence[Bar]) -> bool:
        a, b = self.left.value(bars), self.right.value(bars)
        return {">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[self.op]


class StrategySpec(Contract):
    name: str = Field(min_length=1)
    version: str = Field(min_length=1)
    long: tuple[Condition, ...] = ()
    short: tuple[Condition, ...] = ()
    regimes: tuple[Regime, ...] = ()
    atr_mult: float = Field(default=2.0, gt=0, le=10)

    @model_validator(mode="after")
    def has_a_rule(self) -> StrategySpec:
        if not self.long and not self.short:
            raise ValueError("add at least one long or short condition")
        return self


def build(spec: StrategySpec, atr_mult: float | None = None) -> Strategy:
    """`atr_mult` overrides the spec, so walk-forward can choose it on past data."""
    multiple = spec.atr_mult if atr_mult is None else atr_mult
    operands = [o for c in (*spec.long, *spec.short) for o in (c.left, c.right)]
    lookback = max(ATR_BARS, REGIME_BARS, *(o.bars_needed for o in operands))

    def rule(bars: Sequence[Bar]) -> Signal | None:
        if spec.regimes and classify_regime(bars) not in spec.regimes:
            return None
        buy = bool(spec.long) and all(c.holds(bars) for c in spec.long)
        sell = bool(spec.short) and all(c.holds(bars) for c in spec.short)
        if buy == sell:  # neither, or a contradiction
            return None
        return Signal(
            side=Side.BUY if buy else Side.SELL,
            stop_distance=multiple * atr(bars),
            reason=spec.name,
        )

    return Strategy(spec.name, spec.version, lookback, rule)
