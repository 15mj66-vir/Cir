"""Capital Allocation: share one risk budget between trades. It can cut a trade, never grow it."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
from math import floor

from pydantic import Field

from .contracts import MAX_RISK_FRACTION, Contract


class AllocationRequest(Contract):
    trade_id: str = Field(min_length=1)
    instrument: str = Field(min_length=1)
    lots: int = Field(gt=0, description="Size already approved by the risk engine")
    planned_loss: float = Field(gt=0, description="Planned loss for all those lots, with costs")
    notional: float = Field(gt=0, description="Money or margin the trade ties up")
    priority: float = Field(default=0.0, description="Higher is served first")


class OpenRisk(Contract):
    instrument: str = Field(min_length=1)
    planned_loss: float = Field(ge=0)
    notional: float = Field(ge=0)


class AllocationLimits(Contract):
    capital: float = Field(gt=0)
    max_open_risk_fraction: float = Field(default=0.02, gt=0, le=0.05)
    max_notional_fraction: float = Field(default=1.0, gt=0, le=1.0)
    correlated_above: float = Field(default=0.7, ge=0, le=1)


class Allocation(Contract):
    trade_id: str
    lots: int
    planned_loss: float
    notional: float
    reasons: list[str]


def allocate(
    requests: Sequence[AllocationRequest],
    limits: AllocationLimits,
    open_risks: Sequence[OpenRisk] = (),
    correlations: Mapping[tuple[str, str], float] | None = None,
) -> list[Allocation]:
    """Trades that move together share one 0.5% budget. Unknown correlation counts as together."""
    if len({r.trade_id for r in requests}) != len(requests):
        raise ValueError("trade ids must be unique")
    known = correlations or {}

    def together(a: str, b: str) -> bool:
        if a == b:
            return True
        value = known.get((a, b), known.get((b, a)))
        return value is None or not abs(value) < limits.correlated_above

    held = list(open_risks)
    out: list[Allocation] = []
    per_trade = limits.capital * MAX_RISK_FRACTION
    for r in sorted(requests, key=lambda x: (-x.priority, x.trade_id)):
        group = sum(h.planned_loss for h in held if together(h.instrument, r.instrument))
        room = {
            "one 0.5% budget for trades that move together": per_trade - group,
            "total open-risk limit": limits.capital * limits.max_open_risk_fraction
            - sum(h.planned_loss for h in held),
        }
        money = limits.capital * limits.max_notional_fraction - sum(h.notional for h in held)
        fits = {why: left / (r.planned_loss / r.lots) for why, left in room.items()}
        fits["capital limit"] = money / (r.notional / r.lots)
        # A hair of tolerance: an exact fit must not lose a lot to float rounding.
        lots = max(0, min(r.lots, *(floor(f + 1e-9) for f in fits.values())))
        share = lots / r.lots
        got = Allocation(
            trade_id=r.trade_id, lots=lots, planned_loss=r.planned_loss * share,
            notional=r.notional * share,
            reasons=[why for why, f in fits.items() if floor(f + 1e-9) < r.lots],
        )
        out.append(got)
        if lots:
            held.append(
                OpenRisk(
                    instrument=r.instrument, planned_loss=got.planned_loss, notional=got.notional
                )
            )
    return out
