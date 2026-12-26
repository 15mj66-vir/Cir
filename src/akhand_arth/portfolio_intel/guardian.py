"""Independent portfolio risk guardian. Strategies and optimisers cannot override it."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from ..contracts import MAX_RISK_FRACTION
from .greeks import Position, portfolio_exposure, worst_case


class Mode(StrEnum):
    NORMAL = "normal"
    SAFE = "safe"  # data problem: no orders at all, positions kept
    KILLED = "killed"  # loss limit: only risk-reducing orders


@dataclass(frozen=True)
class Limits:
    capital: float = 2_000_000
    trade_risk: float = MAX_RISK_FRACTION  # 0.5%; there is no "exceptional 1%" mode
    daily_loss: float = 0.015
    margin_use: float = 0.6
    max_quote_age: timedelta = timedelta(seconds=15)
    max_spread: float = 0.05  # (ask - bid) / mid

    def __post_init__(self) -> None:
        if not 0 < self.trade_risk <= MAX_RISK_FRACTION:
            raise ValueError("trade risk cannot exceed 0.5% of capital")


@dataclass(frozen=True)
class Verdict:
    allowed: bool
    reasons: tuple[str, ...] = ()
    worst_loss: float = 0.0
    scenario: tuple[float, float] | None = None


@dataclass
class Guardian:
    limits: Limits = field(default_factory=Limits)
    mode: Mode = Mode.NORMAL
    log: list[tuple[datetime, str]] = field(default_factory=list)

    def observe(self, now: datetime, last_quote: datetime | None, pnl_today: float) -> Mode:
        """Call before every decision. A kill stays until a human resets it."""
        if self.mode is Mode.KILLED:
            return self.mode
        if pnl_today <= -self.limits.daily_loss * self.limits.capital:
            return self._set(Mode.KILLED, now, f"daily loss {pnl_today:.0f}")
        stale = last_quote is None or not (
            timedelta(0) <= now - last_quote <= self.limits.max_quote_age
        )
        if stale:
            return self._set(Mode.SAFE, now, "market data is stale, missing or in the future")
        return self._set(Mode.NORMAL, now, "data fresh")

    def reset(self, now: datetime, actor: str) -> None:
        if not actor.strip():
            raise ValueError("a named person must reset the guardian")
        self._set(Mode.NORMAL, now, f"reset by {actor}")

    def _set(self, mode: Mode, now: datetime, why: str) -> Mode:
        if mode is not self.mode:
            self.mode = mode
            self.log.append((now, f"{mode}: {why}"))
        return mode

    def review(
        self,
        before: Sequence[Position],
        after: Sequence[Position],
        rate: float,
        margin_after: float,
        spread: float,
        beta: Mapping[str, float] | None = None,
        costs: float = 0.0,
    ) -> Verdict:
        """Judge a proposed change by full revaluation of the whole book, not by Greeks."""
        reasons: list[str] = []
        loss, scenario = worst_case(after, rate, beta) if after else (0.0, None)
        loss = max(0.0, costs - loss)
        old = max(0.0, -worst_case(before, rate, beta)[0]) if before else 0.0
        reducing = bool(before) and loss < old
        cap = self.limits.trade_risk * self.limits.capital
        if self.mode is Mode.SAFE:
            reasons.append("safe mode: market data cannot be trusted")
        if self.mode is Mode.KILLED and not reducing:
            reasons.append("kill switch: only risk-reducing changes")
        if loss > cap and not reducing:
            reasons.append(f"worst-case loss {loss:.0f} is above the {cap:.0f} limit")
        if margin_after > self.limits.margin_use * self.limits.capital and not reducing:
            reasons.append("margin limit")
        if spread > self.limits.max_spread:
            reasons.append("bid-ask spread too wide")
        return Verdict(not reasons, tuple(reasons), loss, scenario)

    def describe(self, book: Sequence[Position], rate: float) -> dict[str, float]:
        return portfolio_exposure(book, rate).__dict__.copy()
