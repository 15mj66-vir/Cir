"""Deterministic planned-risk calculation; never an order-placement module."""

from math import floor, isfinite

from .contracts import RiskDecision, RiskRequest, Side


def evaluate_risk(request: RiskRequest) -> RiskDecision:
    cap = request.capital * request.risk_fraction

    def deny(reason: str, loss: float = 0.0) -> RiskDecision:
        return RiskDecision(
            allowed=False, max_planned_loss=cap, estimated_loss=loss, quantity=0, reasons=[reason]
        )

    if request.estimated_round_trip_cost is None:
        return deny("estimated round-trip cost is missing")
    distance = abs(request.entry_price - request.stop_price)
    if distance <= 0:
        return deny("entry and stop must differ")
    if request.side is Side.BUY and request.stop_price > request.entry_price:
        return deny("a buy needs its stop below entry")
    if request.side is Side.SELL and request.stop_price < request.entry_price:
        return deny("a sell needs its stop above entry")

    # Fixed and per-unit costs both sit inside the ceiling.
    available = cap - request.estimated_round_trip_cost
    if available <= 0:
        return deny(
            "estimated costs consume the entire risk budget", request.estimated_round_trip_cost
        )
    per_lot = (distance + request.estimated_cost_per_unit) * request.quantity_multiplier
    if not isfinite(available / per_lot):
        return deny("position size is not computable")
    lots = floor(available / per_lot)
    if lots < 1:
        return deny(
            "minimum tradable quantity exceeds the planned-risk ceiling",
            per_lot + request.estimated_round_trip_cost,
        )
    loss = lots * per_lot + request.estimated_round_trip_cost
    if loss > cap:  # floating-point rounding must never breach the ceiling
        lots -= 1
        loss = lots * per_lot + request.estimated_round_trip_cost
        if lots < 1:
            return deny("minimum tradable quantity exceeds the planned-risk ceiling", loss)
    return RiskDecision(
        allowed=True,
        max_planned_loss=cap,
        estimated_loss=loss,
        quantity=lots,
        units=lots * request.quantity_multiplier,
    )
