from datetime import date, timedelta
from decimal import Decimal

import pytest

from akhand_arth.contracts import Side
from akhand_arth.costs import CostSchedule
from akhand_arth.instruments import InstrumentMaster, InstrumentSpec, Segment
from akhand_arth.market_data import Venue
from akhand_arth.position_sizing import SizingInputError, build_cost_aware_risk_request
from akhand_arth.risk import evaluate_risk


def make_inputs(today: date):
    master = InstrumentMaster(
        [
            InstrumentSpec(
                instrument_id="NIFTY-FUT",
                venue=Venue.NSE,
                segment=Segment.FUTURE,
                lot_size=25,
                tick_size=Decimal("0.05"),
                expiry=today + timedelta(days=30),
            )
        ],
        source="exchange instrument master",
        as_of=today,
    )
    costs = CostSchedule(
        source="broker charge schedule",
        as_of=today,
        brokerage_per_order=20,
        buy_tax_rate=0.0001,
        sell_tax_rate=0.0005,
        exchange_rate=0.00005,
        gst_rate=0.18,
        slippage_rate=0.0005,
        spread_rate=0.0002,
    )
    return master, costs


def test_cost_aware_request_includes_brokerage_fees_spread_and_slippage():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    request = build_cost_aware_risk_request(
        capital=2_000_000,
        instrument_id="NIFTY-FUT",
        lot_size=25,
        entry_price=25000,
        stop_price=24900,
        side=Side.BUY,
        instrument_master=master,
        costs=costs,
        today=today,
    )
    assert request.quantity_multiplier == 25
    assert request.estimated_round_trip_cost == pytest.approx(47.2)
    expected_variable = max(
        costs.fees_per_unit(25000, 24900), costs.fees_per_unit(24900, 25000)
    ) + (25000 + 24900) * (costs.slippage_rate + costs.spread_rate)
    assert request.estimated_cost_per_unit == pytest.approx(expected_variable)
    decision = evaluate_risk(request)
    assert decision.allowed
    assert decision.estimated_loss <= 10_000


@pytest.mark.parametrize("lot_size,entry,stop", [(50, 25000, 24900), (25, 25000.03, 24900)])
def test_invalid_lot_or_tick_is_rejected(lot_size, entry, stop):
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    with pytest.raises(SizingInputError):
        build_cost_aware_risk_request(
            capital=2_000_000,
            instrument_id="NIFTY-FUT",
            lot_size=lot_size,
            entry_price=entry,
            stop_price=stop,
            side=Side.BUY,
            instrument_master=master,
            costs=costs,
            today=today,
        )


def test_stale_cost_schedule_is_rejected():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today - timedelta(days=8))
    with pytest.raises(SizingInputError, match="stale"):
        build_cost_aware_risk_request(
            capital=2_000_000,
            instrument_id="NIFTY-FUT",
            lot_size=25,
            entry_price=25000,
            stop_price=24900,
            side=Side.BUY,
            instrument_master=master,
            costs=costs,
            today=today,
        )


def test_stale_instrument_master_is_rejected():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today - timedelta(days=1))
    costs = costs.model_copy(update={"as_of": today})
    with pytest.raises(SizingInputError, match="instrument master"):
        build_cost_aware_risk_request(
            capital=2_000_000,
            instrument_id="NIFTY-FUT",
            lot_size=25,
            entry_price=25000,
            stop_price=24900,
            side=Side.BUY,
            instrument_master=master,
            costs=costs,
            today=today,
        )


def test_future_dated_cost_schedule_is_rejected():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    costs = costs.model_copy(update={"as_of": today + timedelta(days=1)})
    with pytest.raises(SizingInputError, match="future"):
        build_cost_aware_risk_request(
            capital=2_000_000,
            instrument_id="NIFTY-FUT",
            lot_size=25,
            entry_price=25000,
            stop_price=24900,
            side=Side.BUY,
            instrument_master=master,
            costs=costs,
            today=today,
        )


def test_negative_cost_schedule_age_limit_is_rejected():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    with pytest.raises(SizingInputError, match="maximum cost age"):
        build_cost_aware_risk_request(
            capital=2_000_000,
            instrument_id="NIFTY-FUT",
            lot_size=25,
            entry_price=25000,
            stop_price=24900,
            side=Side.BUY,
            instrument_master=master,
            costs=costs,
            today=today,
            max_cost_age_days=-1,
        )


def test_sell_request_uses_conservative_round_trip_costs():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    request = build_cost_aware_risk_request(
        capital=2_000_000,
        instrument_id="NIFTY-FUT",
        lot_size=25,
        entry_price=25000,
        stop_price=25100,
        side=Side.SELL,
        instrument_master=master,
        costs=costs,
        today=today,
    )
    expected_variable = max(
        costs.fees_per_unit(25000, 25100),
        costs.fees_per_unit(25100, 25000),
    ) + (25000 + 25100) * (costs.slippage_rate + costs.spread_rate)
    assert request.quantity_multiplier == 25
    assert request.estimated_cost_per_unit == pytest.approx(expected_variable)
    decision = evaluate_risk(request)
    assert decision.allowed
    assert decision.estimated_loss <= 10_000


def test_buy_and_sell_mirrored_prices_have_equal_conservative_costs():
    today = date(2026, 12, 20)
    master, costs = make_inputs(today)
    buy = build_cost_aware_risk_request(
        capital=2_000_000,
        instrument_id="NIFTY-FUT",
        lot_size=25,
        entry_price=25000,
        stop_price=24900,
        side=Side.BUY,
        instrument_master=master,
        costs=costs,
        today=today,
    )
    sell = build_cost_aware_risk_request(
        capital=2_000_000,
        instrument_id="NIFTY-FUT",
        lot_size=25,
        entry_price=24900,
        stop_price=25000,
        side=Side.SELL,
        instrument_master=master,
        costs=costs,
        today=today,
    )
    buy_decision = evaluate_risk(buy)
    sell_decision = evaluate_risk(sell)
    assert buy.estimated_cost_per_unit == pytest.approx(sell.estimated_cost_per_unit)
    assert buy_decision.quantity == sell_decision.quantity
    assert buy_decision.estimated_loss == pytest.approx(sell_decision.estimated_loss)
    assert buy_decision.estimated_loss <= 10_000
    assert sell_decision.estimated_loss <= 10_000
