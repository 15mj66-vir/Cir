"""Compose dated instrument and cost data into a fail-closed planned-risk request."""

from __future__ import annotations

from datetime import date

from .contracts import RiskRequest, Side
from .costs import CostSchedule
from .instruments import InstrumentMaster


class SizingInputError(ValueError):
    """Raised when instrument or transaction-cost inputs are unsafe for sizing."""


def build_cost_aware_risk_request(
    *,
    capital: float,
    instrument_id: str,
    lot_size: int,
    entry_price: float,
    stop_price: float,
    side: Side,
    instrument_master: InstrumentMaster,
    costs: CostSchedule,
    today: date | None = None,
    max_cost_age_days: int = 7,
) -> RiskRequest:
    """Build a RiskRequest using validated lot/tick data and all estimated trade costs.

    The cost schedule and instrument master must be dated, current inputs. The
    caller must source them from an authoritative broker/exchange file; this
    function does not fetch rates or instrument definitions.
    """
    current_date = today or date.today()
    if max_cost_age_days < 0:
        raise SizingInputError("maximum cost age cannot be negative")
    cost_age = (current_date - costs.as_of).days
    if cost_age < 0:
        raise SizingInputError("cost schedule is dated in the future")
    if cost_age > max_cost_age_days:
        raise SizingInputError("cost schedule is stale")

    # Validate numeric prices before Decimal tick arithmetic in InstrumentMaster.
    request = RiskRequest(
        capital=capital,
        entry_price=entry_price,
        stop_price=stop_price,
        side=side,
        quantity_multiplier=lot_size,
        estimated_round_trip_cost=costs.fixed_round_trip,
        estimated_cost_per_unit=costs.planned_per_unit(entry_price, stop_price),
    )
    problems = instrument_master.problems(
        instrument_id, lot_size, [entry_price, stop_price], current_date
    )
    if problems:
        raise SizingInputError("; ".join(problems))

    spec = instrument_master.get(instrument_id)
    if spec is None:  # Kept explicit even though problems() already checks this.
        raise SizingInputError("unknown instrument")
    if request.quantity_multiplier != spec.lot_size:
        raise SizingInputError("quantity multiplier does not match the instrument lot size")
    return request
