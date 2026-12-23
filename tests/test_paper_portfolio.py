from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.paper_orders import PaperOrderLifecycle
from akhand_arth.paper_portfolio import (
    PortfolioValuationError,
    PositionMark,
    value_paper_portfolio,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def filled_order(engine, *, side="buy", proposal_id="p1"):
    order = engine.place(
        proposal_id=proposal_id,
        instrument="NIFTY-FUT",
        side=side,
        quantity=5,
        stop_price=99 if side == "buy" else 101,
        target_price=105 if side == "buy" else 95,
        at=NOW,
    )
    engine.fill(order.order_id, quantity=5, price=100, at=NOW)
    return order


def mark(order, **overrides):
    values = dict(
        order_id=order.order_id,
        mark_price=102,
        observed_at=NOW,
        source="test-feed",
        currency="INR",
        contract_multiplier=25,
        estimated_entry_cost_per_unit=1,
        estimated_exit_cost_per_unit=1,
    )
    values.update(overrides)
    return PositionMark(**values)


def test_open_long_position_exposure_and_estimated_net_pnl():
    engine = PaperOrderLifecycle()
    order = filled_order(engine)
    report = value_paper_portfolio([order], [mark(order)], as_of=NOW)
    row = report.positions[0]
    assert row.gross_market_value == pytest.approx(12_750)
    assert row.unrealized_gross_pnl == pytest.approx(250)
    assert row.unrealized_estimated_costs == pytest.approx(10)
    assert row.unrealized_estimated_net_pnl == pytest.approx(240)
    assert report.complete is True
    assert report.totals_by_currency["INR"]["gross_market_value"] == pytest.approx(12_750)


def test_short_position_has_negative_signed_market_value_and_correct_pnl():
    engine = PaperOrderLifecycle()
    order = filled_order(engine, side="sell")
    row = value_paper_portfolio([order], [mark(order)], as_of=NOW).positions[0]
    assert row.signed_market_value == pytest.approx(-12_750)
    assert row.unrealized_gross_pnl == pytest.approx(-250)


def test_realized_pnl_and_costs_after_stop_trigger():
    engine = PaperOrderLifecycle()
    order = filled_order(engine)
    engine.mark_price(order.order_id, price=98, at=NOW + timedelta(seconds=1))
    valuation = value_paper_portfolio(
        [order],
        [mark(order, observed_at=NOW + timedelta(seconds=1))],
        as_of=NOW + timedelta(seconds=1),
    )
    row = valuation.positions[0]
    assert row.open_quantity == 0
    assert row.realized_gross_pnl == pytest.approx(-250)
    assert row.realized_estimated_costs == pytest.approx(10)
    assert row.realized_estimated_net_pnl == pytest.approx(-260)


def test_missing_or_stale_mark_makes_report_incomplete_without_fake_pnl():
    engine = PaperOrderLifecycle()
    order = filled_order(engine)
    missing = value_paper_portfolio([order], [], as_of=NOW)
    stale = value_paper_portfolio(
        [order],
        [mark(order, observed_at=NOW - timedelta(minutes=1))],
        as_of=NOW,
    )
    assert missing.complete is False and missing.missing_order_ids == (order.order_id,)
    assert stale.complete is False and stale.stale_order_ids == (order.order_id,)
    assert missing.positions == () and stale.positions == ()


def test_rejects_duplicate_or_unknown_marks_and_invalid_inputs():
    engine = PaperOrderLifecycle()
    order = filled_order(engine)
    quote = mark(order)
    with pytest.raises(PortfolioValuationError, match="duplicate mark"):
        value_paper_portfolio([order], [quote, quote], as_of=NOW)
    unknown = mark(order, order_id="unknown")
    with pytest.raises(PortfolioValuationError, match="unknown orders"):
        value_paper_portfolio([order], [unknown], as_of=NOW)
    with pytest.raises(PortfolioValuationError, match="positive"):
        value_paper_portfolio([order], [mark(order, contract_multiplier=0)], as_of=NOW)
