from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_trade_attribution import build_paper_trade_attribution


def fill(fill_id, quantity, price, costs, timestamp):
    return SimpleNamespace(
        fill_id=fill_id,
        approval_request_id=f"approval-{fill_id}",
        asset="NIFTY",
        quantity=quantity,
        fill_price=price,
        notional=quantity * price,
        total_costs=costs,
        slippage_cost=costs / 2,
        brokerage=costs / 4,
        other_costs=costs / 4,
        filled_at_utc=timestamp,
        execution_mode="paper_only",
        live_order_submitted=False,
    )


def test_trade_attribution_matches_partial_fifo_exit_and_holding_period(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 10, 100, 10, "2026-12-26T09:00:00+00:00"))
    ledger.record_buy(fill("buy-2", 10, 120, 10, "2026-12-26T09:01:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=12,
        price=130,
        brokerage=5,
        other_costs=5,
        occurred_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )

    report = build_paper_trade_attribution(ledger.database_path)
    assert report.reconciled
    assert report.matched_trade_count == 2
    assert report.closed_quantity == 12
    assert report.total_exit_costs == pytest.approx(10)
    assert report.net_realized_pnl == pytest.approx(298)
    assert report.gross_realized_pnl == pytest.approx(308)
    assert report.average_holding_seconds == pytest.approx(7_170)
    assert [item.buy_fill_id for item in report.trades] == ["buy-1", "buy-2"]
    assert [item.quantity for item in report.trades] == [10, 2]
    assert [item.realized_pnl for item in report.trades] == pytest.approx(
        [281.6666666667, 16.3333333333]
    )


def test_trade_attribution_normalizes_offsets_before_fifo_order(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    ledger.record_buy(
        fill("buy-utc-later", 2, 100, 0, "2026-12-26T10:00:00+02:00")
    )
    ledger.record_buy(
        fill("buy-utc-earlier", 2, 110, 0, "2026-12-26T07:30:00+00:00")
    )
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=2,
        price=120,
        brokerage=0,
        other_costs=0,
        occurred_at=datetime(2026, 12, 26, 10, 30, tzinfo=UTC),
    )
    report = build_paper_trade_attribution(ledger.database_path)
    assert report.reconciled
    assert report.trades[0].buy_fill_id == "buy-utc-earlier"
    assert report.trades[0].holding_seconds == pytest.approx(10_800)


def test_trade_attribution_detects_sell_journal_realized_pnl_tampering(tmp_path):
    import sqlite3

    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    ledger.record_buy(fill("buy-1", 5, 100, 0, "2026-12-26T09:00:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=5,
        price=110,
        brokerage=0,
        other_costs=0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    with sqlite3.connect(ledger.database_path) as db:
        db.execute(
            "UPDATE paper_account_events SET realized_pnl = realized_pnl + 1 "
            "WHERE event_id = 'sell-1'"
        )
    report = build_paper_trade_attribution(ledger.database_path)
    assert not report.reconciled
    assert any("P&L differs" in error for error in report.errors)


def test_trade_attribution_rejects_naive_event_timestamp(tmp_path):
    import sqlite3

    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    ledger.record_buy(fill("buy-1", 5, 100, 0, "2026-12-26T09:00:00+00:00"))
    with sqlite3.connect(ledger.database_path) as db:
        db.execute(
            "UPDATE paper_account_events SET occurred_at_utc = ? "
            "WHERE event_id = 'buy-1'",
            ("2026-12-26T09:00:00",),
        )
    report = build_paper_trade_attribution(ledger.database_path)
    assert not report.reconciled
    assert any("timezone-aware" in error for error in report.errors)
