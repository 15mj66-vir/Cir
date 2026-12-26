from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_attribution import build_paper_attribution


def fill(fill_id, asset, quantity, price, costs, timestamp):
    return SimpleNamespace(
        fill_id=fill_id,
        approval_request_id=f"approval-{fill_id}",
        asset=asset,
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


def test_sector_attribution_reconciles_to_account_snapshot(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    ledger.record_buy(fill("nifty-buy", "NIFTY", 10, 100, 10, "2026-12-26T10:00:00+00:00"))
    ledger.record_buy(fill("bank-buy", "BANKNIFTY", 5, 200, 10, "2026-12-26T10:01:00+00:00"))
    ledger.record_sell(
        event_id="nifty-sell",
        asset="NIFTY",
        quantity=2,
        price=120,
        brokerage=2,
        other_costs=3,
        occurred_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )
    snapshot = ledger.snapshot(marks={"NIFTY": 130, "BANKNIFTY": 210})
    report = build_paper_attribution(
        snapshot,
        asset_to_sector={"NIFTY": "Index", "BANKNIFTY": "Index"},
    )
    assert len(report.sector_attribution) == 1
    sector = report.sector_attribution[0]
    assert sector.sector == "Index"
    assert sector.assets == ("BANKNIFTY", "NIFTY")
    assert report.total_realized_pnl == pytest.approx(
        sum(snapshot.realized_pnl_by_asset.values())
    )
    assert report.total_unrealized_pnl == pytest.approx(snapshot.unrealized_pnl)
    assert report.total_pnl == pytest.approx(
        snapshot.realized_pnl + snapshot.unrealized_pnl
    )


def test_sector_attribution_requires_complete_mapping(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=10_000)
    ledger.record_buy(fill("buy-1", "NIFTY", 2, 100, 0, "2026-12-26T10:00:00+00:00"))
    with pytest.raises(ValueError, match="sector mapping missing"):
        build_paper_attribution(ledger.snapshot(), asset_to_sector={})
