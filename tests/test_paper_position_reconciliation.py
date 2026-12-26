import sqlite3
from datetime import UTC, datetime

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.position_reconciliation import reconcile_paper_positions
import pytest


def make_fill(fill_id, quantity, price, costs, timestamp):
    from types import SimpleNamespace

    return SimpleNamespace(
        execution_mode="paper_only",
        live_order_submitted=False,
        fill_id=fill_id,
        approval_request_id=f"approval-{fill_id}",
        asset="NIFTY",
        quantity=quantity,
        fill_price=price,
        notional=quantity * price,
        total_costs=costs,
        slippage_cost=costs,
        brokerage=0.0,
        other_costs=0.0,
        filled_at_utc=timestamp,
    )


def test_independent_fifo_reconciliation_tracks_partial_exits_and_lot_pnl(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=100_000)
    ledger.record_buy(make_fill("buy-1", 10, 100, 10, "2026-12-26T09:00:00+00:00"))
    ledger.record_buy(make_fill("buy-2", 10, 120, 10, "2026-12-26T09:01:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=12,
        price=130,
        brokerage=5,
        other_costs=5,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    report = reconcile_paper_positions(path)
    assert report.reconciled
    assert report.positions[0].bought_quantity == 20
    assert report.positions[0].sold_quantity == 12
    assert report.positions[0].expected_open_quantity == 8
    assert report.positions[0].expected_realized_pnl == 298
    assert report.positions[0].recorded_realized_pnl == 298
    assert [lot.expected_remaining_quantity for lot in report.lots] == [0, 8]
    assert [lot.realized_pnl_allocated for lot in report.lots] == pytest.approx(
        [281.6666666666667, 16.33333333333333]
    )


def test_independent_fifo_reconciliation_detects_corrupted_remaining_lot(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=100_000)
    ledger.record_buy(make_fill("buy-1", 10, 100, 0, "2026-12-26T09:00:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=4,
        price=110,
        brokerage=0,
        other_costs=0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE paper_lots SET remaining_quantity = 7 WHERE lot_id = 'buy-1'"
        )
    report = reconcile_paper_positions(path)
    assert not report.reconciled
    assert any("remaining quantity mismatch" in error for error in report.errors)


def test_independent_fifo_reconciliation_detects_realized_pnl_drift(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=100_000)
    ledger.record_buy(make_fill("buy-1", 10, 100, 0, "2026-12-26T09:00:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=4,
        price=110,
        brokerage=0,
        other_costs=0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE paper_account_events SET realized_pnl = realized_pnl + 3 "
            "WHERE event_id = 'sell-1'"
        )
    report = reconcile_paper_positions(path)
    assert not report.reconciled
    assert any("realized P&L differs" in error for error in report.errors)
