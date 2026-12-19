"""Broker-neutral, non-submitting order preview contracts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timedelta

from pydantic import Field, model_validator

from .contracts import Contract, RiskDecision, RiskRequest, Side
from .risk import evaluate_risk


class OrderPreviewRequest(Contract):
    preview_id: str = Field(min_length=1, max_length=100)
    instrument: str = Field(min_length=1, max_length=100)
    side: Side
    entry_price: float = Field(gt=0)
    stop_price: float = Field(gt=0)
    lot_size: float = Field(gt=0)
    strategy: str = Field(min_length=1, max_length=100)
    strategy_version: str = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def stop_on_losing_side(self) -> OrderPreviewRequest:
        wrong = (
            self.stop_price >= self.entry_price
            if self.side is Side.BUY
            else self.stop_price <= self.entry_price
        )
        if wrong:
            raise ValueError("stop must be on the losing side of entry")
        return self


class OrderPreview(Contract):
    preview_id: str
    preview_hash: str
    instrument: str
    side: Side
    entry_price: float
    stop_price: float
    lot_size: float
    lots: int
    units: float
    max_planned_loss: float
    estimated_loss: float
    expires_at: datetime
    cost_schedule_source: str
    cost_schedule_as_of: str
    data_quality_verified: bool
    execution_mode: str = "preview_only"
    executable: bool = False


def build_order_preview(
    request: OrderPreviewRequest,
    risk_request: RiskRequest,
    *,
    cost_schedule_source: str,
    cost_schedule_as_of: str,
    data_quality_verified: bool,
    now: datetime,
    lifetime: timedelta = timedelta(minutes=2),
) -> tuple[OrderPreview | None, RiskDecision]:
    """Calculate a preview only. This function has no broker or order side effects."""
    decision = evaluate_risk(risk_request)
    if not decision.allowed or not data_quality_verified:
        return None, decision
    body = {
        "preview_id": request.preview_id,
        "instrument": request.instrument,
        "side": request.side.value,
        "entry_price": request.entry_price,
        "stop_price": request.stop_price,
        "lot_size": request.lot_size,
        "lots": decision.quantity,
        "units": decision.units,
        "max_planned_loss": decision.max_planned_loss,
        "estimated_loss": decision.estimated_loss,
        "expires_at": (now + lifetime).isoformat(),
        "cost_schedule_source": cost_schedule_source,
        "cost_schedule_as_of": cost_schedule_as_of,
        "data_quality_verified": data_quality_verified,
        "execution_mode": "preview_only",
        "executable": False,
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return OrderPreview(**body, preview_hash=digest), decision
