"""Deterministic planned-risk calculation; never an order-placement module."""
from math import floor

from .contracts import RiskDecision, RiskRequest


def evaluate_risk(request: RiskRequest) -> RiskDecision:
    cap = request.capital * request.risk_fraction
    distance = abs(request.entry_price - request.stop_price)
    if distance <= 0:
        return RiskDecision(allowed=False, max_planned_loss=cap, estimated_loss=0, quantity=0,
                            reasons=["entry and stop must differ"])

    per_unit_loss = distance * request.quantity_multiplier
    if per_unit_loss <= 0:
        return RiskDecision(allowed=False, max_planned_loss=cap, estimated_loss=0, quantity=0,
                            reasons=["invalid per-unit loss"])

    # Reserve estimated round-trip costs inside the configured ceiling.
    available = cap - request.estimated_round_trip_cost
    if available <= 0:
        return RiskDecision(allowed=False, max_planned_loss=cap,
                            estimated_loss=request.estimated_round_trip_cost, quantity=0,
                            reasons=["estimated costs consume the entire risk budget"])

    quantity = floor(available / per_unit_loss)
    estimated = quantity * per_unit_loss + request.estimated_round_trip_cost
    allowed = quantity >= 1 and estimated <= cap
    reasons = [] if allowed else ["minimum tradable quantity exceeds the planned-risk ceiling"]
    return RiskDecision(allowed=allowed, max_planned_loss=cap, estimated_loss=estimated,
                        quantity=quantity if allowed else 0, reasons=reasons)
