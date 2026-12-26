from datetime import UTC, datetime
from types import SimpleNamespace
import sqlite3

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_equity import PaperEquityCurveStore


def paper_fill():
    return SimpleNamespace(
        fill_id="fill-1",
        approval_request_id="approval-1",
        asset="NIFTY",
        quantity=10,
        fill_price=100.0,
        notional=1_000.0,
        total_costs=10.0,
        slippage_cost=2.0,
        brokerage=5.0,
        other_costs=3.0,
        filled_at_utc="2026-12-26T10:00:00+00:00",
        execution_mode="paper_only",
        live_order_submitted=False,
    )


def test_equity_snapshot_persists_after_restart(tmp_path):
    account = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    account.record_buy(paper_fill())
    store_path = tmp_path / "equity.sqlite"
    store = PaperEquityCurveStore(store_path)
    captured = store.capture(
        snapshot_id="snap-1",
        observed_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
        accounting=account,
        marks={"NIFTY": 110},
    )
    assert captured.total_equity == pytest.approx(10_090)
    recovered = PaperEquityCurveStore(store_path).list_snapshots()
    assert len(recovered) == 1
    assert recovered[0].snapshot_id == "snap-1"
    assert recovered[0].reconciled


def test_equity_snapshot_blocks_when_accounting_does_not_reconcile(tmp_path):
    account_path = tmp_path / "account.sqlite"
    account = PaperAccountingLedger(account_path, initial_cash=10_000)
    account.record_buy(paper_fill())
    with sqlite3.connect(account_path) as db:
        db.execute("UPDATE paper_account SET cash_balance = cash_balance - 1")
    store = PaperEquityCurveStore(tmp_path / "equity.sqlite")
    with pytest.raises(ValueError, match="accounting reconciliation failed"):
        store.capture(
            snapshot_id="snap-blocked",
            observed_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
            accounting=account,
        )
    assert store.list_snapshots() == ()


def test_equity_snapshot_rejects_duplicate_timestamp_and_naive_time(tmp_path):
    account = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    store = PaperEquityCurveStore(tmp_path / "equity.sqlite")
    at = datetime(2026, 12, 26, 11, 0, tzinfo=UTC)
    store.capture(snapshot_id="snap-1", observed_at=at, accounting=account)
    with pytest.raises(ValueError, match="duplicate equity snapshot"):
        store.capture(snapshot_id="snap-2", observed_at=at, accounting=account)
    with pytest.raises(ValueError, match="timezone-aware"):
        store.capture(
            snapshot_id="snap-3",
            observed_at=datetime(2026, 12, 26, 11, 0),
            accounting=account,
        )
