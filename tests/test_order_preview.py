from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.contracts import RiskRequest, Side
from akhand_arth.order_preview import OrderPreviewRequest, build_order_preview


def request(**changes):
    body = {
        "preview_id": "preview-001",
        "instrument": "NSE:EXAMPLE",
        "side": Side.BUY,
        "entry_price": 100,
        "stop_price": 95,
        "lot_size": 50,
        "strategy": "breakout",
        "strategy_version": "v1",
    }
    return OrderPreviewRequest(**(body | changes))


def risk_request(**changes):
    body = {
        "capital": 2_000_000,
        "risk_fraction": 0.005,
        "entry_price": 100,
        "stop_price": 95,
        "side": Side.BUY,
        "quantity_multiplier": 50,
        "estimated_round_trip_cost": 100,
        "estimated_cost_per_unit": 0.1,
    }
    return RiskRequest(**(body | changes))


def test_preview_is_non_executable_and_hashes_all_preview_fields():
    now = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    preview, decision = build_order_preview(
        request(),
        risk_request(),
        cost_schedule_source="test-costs",
        cost_schedule_as_of="2026-12-20",
        data_quality_verified=True,
        now=now,
    )
    assert decision.allowed
    assert preview is not None
    assert preview.execution_mode == "preview_only"
    assert preview.executable is False
    assert preview.lots == decision.quantity
    assert preview.units == decision.units
    assert preview.estimated_loss <= preview.max_planned_loss
    assert preview.expires_at == now + timedelta(minutes=2)
    assert len(preview.preview_hash) == 64


def test_preview_is_denied_when_market_data_is_not_verified():
    preview, decision = build_order_preview(
        request(),
        risk_request(),
        cost_schedule_source="test-costs",
        cost_schedule_as_of="2026-12-20",
        data_quality_verified=False,
        now=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    assert decision.allowed
    assert preview is None


def test_preview_is_denied_when_risk_budget_is_exceeded():
    preview, decision = build_order_preview(
        request(),
        risk_request(estimated_round_trip_cost=10_001),
        cost_schedule_source="test-costs",
        cost_schedule_as_of="2026-12-20",
        data_quality_verified=True,
        now=datetime(2026, 12, 20, 10, 0, tzinfo=UTC),
    )
    assert preview is None
    assert decision.allowed is False


@pytest.mark.parametrize(
    "side,stop",
    [(Side.BUY, 100), (Side.BUY, 105), (Side.SELL, 100), (Side.SELL, 95)],
)
def test_preview_rejects_stop_on_wrong_side(side, stop):
    with pytest.raises(ValidationError):
        request(side=side, stop_price=stop)


def test_preview_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        request(live_order_enabled=True)
