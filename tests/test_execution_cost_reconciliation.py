import pytest

from akhand_arth.execution_cost_reconciliation import (
    ActualFill,
    ExecutionCostError,
    reconcile_execution_costs,
)


def test_reconciles_weighted_actual_fill_slippage_and_cost_variance():
    report = reconcile_execution_costs(
        side="buy",
        requested_quantity=10,
        reference_price=100,
        fills=(
            ActualFill(quantity=4, price=100.5, side="buy"),
            ActualFill(quantity=6, price=101, side="buy"),
        ),
        estimated_cost=25,
        actual_cost=31.5,
    )
    assert report.complete
    assert report.filled_quantity == 10
    assert report.average_fill_price == pytest.approx(100.8)
    assert report.gross_slippage == pytest.approx(8)
    assert report.gross_slippage_bps == pytest.approx(80)
    assert report.cost_variance == pytest.approx(6.5)


def test_partial_fill_reports_remaining_quantity_without_marking_complete():
    report = reconcile_execution_costs(
        side="sell",
        requested_quantity=10,
        reference_price=100,
        fills=(ActualFill(quantity=3, price=99.5, side="sell"),),
        estimated_cost=10,
        actual_cost=4,
    )
    assert not report.complete
    assert report.filled_quantity == 3
    assert report.remaining_quantity == 7
    assert report.gross_slippage == pytest.approx(1.5)


@pytest.mark.parametrize(
    ("fills", "message"),
    [
        ((), "at least one"),
        ((ActualFill(11, 100, "buy"),), "exceed"),
        ((ActualFill(2, 100, "sell"),), "side does not match"),
    ],
)
def test_rejects_invalid_actual_fill_sets(fills, message):
    with pytest.raises(ExecutionCostError, match=message):
        reconcile_execution_costs(
            side="buy",
            requested_quantity=10,
            reference_price=100,
            fills=fills,
            estimated_cost=10,
            actual_cost=10,
        )


def test_rejects_invalid_costs_and_prices():
    with pytest.raises(ExecutionCostError, match="reference price"):
        reconcile_execution_costs(
            side="buy",
            requested_quantity=1,
            reference_price=0,
            fills=(ActualFill(1, 100, "buy"),),
            estimated_cost=1,
            actual_cost=1,
        )
    with pytest.raises(ExecutionCostError, match="actual cost"):
        reconcile_execution_costs(
            side="buy",
            requested_quantity=1,
            reference_price=100,
            fills=(ActualFill(1, 100, "buy"),),
            estimated_cost=1,
            actual_cost=-1,
        )
