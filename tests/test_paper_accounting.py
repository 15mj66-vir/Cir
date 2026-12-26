from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.strategy_registry import StrategyPromotionEvidence, StrategyRegistry


def promote(registry, strategy_id, version, approval_id):
    return registry.promote_to_active(
        strategy_id=strategy_id,
        version=version,
        evidence=StrategyPromotionEvidence(
            validation_passed=True,
            sample_count=60,
            minimum_sample_count=30,
            approval_id=approval_id,
            approved_by="test-reviewer",
            evidence_sha256="a" * 64,
        ),
    )


def active_registry(path):
    registry = StrategyRegistry(path)
    registry.create_strategy(
        strategy_id="orb-nifty-v1",
        family="opening-range-breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    promote(registry, "orb-nifty-v1", 1, "approval-orb-nifty-v1")
    return registry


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


def test_buy_cash_debit_mark_to_market_and_restart_recovery(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 100, 100, 100, "2026-12-26T10:00:00+00:00"))

    reopened = PaperAccountingLedger(path, initial_cash=100_000)
    snapshot = reopened.snapshot(marks={"NIFTY": 110})
    assert snapshot.cash_balance == pytest.approx(89_900)
    assert snapshot.positions == {"NIFTY": 100}
    assert snapshot.average_cost_by_asset == {"NIFTY": pytest.approx(101)}
    assert snapshot.market_value == pytest.approx(11_000)
    assert snapshot.unrealized_pnl == pytest.approx(900)
    assert snapshot.market_value_by_asset == {"NIFTY": pytest.approx(11_000)}
    assert snapshot.unrealized_pnl_by_asset == {"NIFTY": pytest.approx(900)}
    assert snapshot.total_equity == pytest.approx(100_900)


def test_fifo_partial_sell_realizes_net_pnl_and_updates_cash(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 10, 100, 10, "2026-12-26T10:00:00+00:00"))
    ledger.record_buy(fill("buy-2", 10, 120, 10, "2026-12-26T10:01:00+00:00"))

    realized = ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=12,
        price=130,
        brokerage=5,
        other_costs=5,
        occurred_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )
    snapshot = ledger.snapshot(marks={"NIFTY": 130})
    assert realized == pytest.approx(298)
    assert snapshot.positions == {"NIFTY": 8}
    assert snapshot.average_cost_by_asset == {"NIFTY": pytest.approx(121)}
    assert snapshot.cash_balance == pytest.approx(99_330)
    assert snapshot.realized_pnl == pytest.approx(298)
    assert snapshot.unrealized_pnl == pytest.approx(72)
    assert snapshot.realized_pnl_by_asset == {"NIFTY": pytest.approx(298)}
    assert snapshot.unrealized_pnl_by_asset == {"NIFTY": pytest.approx(72)}


def test_accounting_rejects_oversell_and_duplicate_sell(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    ledger.record_buy(fill("buy-1", 10, 100, 0, "2026-12-26T10:00:00+00:00"))
    args = {
        "event_id": "sell-1",
        "asset": "NIFTY",
        "quantity": 11,
        "price": 110,
        "brokerage": 0,
        "other_costs": 0,
        "occurred_at": datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    }
    with pytest.raises(ValueError, match="exceeds available"):
        ledger.record_sell(**args)
    args["quantity"] = 2
    ledger.record_sell(**args)
    with pytest.raises(ValueError, match="duplicate paper accounting event"):
        ledger.record_sell(**args)


def test_accounting_rejects_insufficient_cash_and_bad_initial_capital(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=1_000)
    with pytest.raises(ValueError, match="insufficient paper cash"):
        ledger.record_buy(fill("buy-1", 10, 100, 1, "2026-12-26T10:00:00+00:00"))
    with pytest.raises(ValueError, match="does not match existing"):
        PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=2_000)


def test_accounting_reconciliation_matches_cash_and_open_positions(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 10, 100, 10, "2026-12-26T10:00:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=4,
        price=120,
        brokerage=2,
        other_costs=3,
        occurred_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )
    report = ledger.reconcile()
    assert report.reconciled
    assert report.expected_cash == pytest.approx(report.recorded_cash)
    assert report.expected_positions == {"NIFTY": 6}
    assert report.recorded_positions == {"NIFTY": 6}
    assert report.event_count == 2


def test_accounting_reconciliation_fails_closed_on_cash_drift(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 10, 100, 10, "2026-12-26T10:00:00+00:00"))
    import sqlite3

    with sqlite3.connect(path) as db:
        db.execute("UPDATE paper_account SET cash_balance = cash_balance + 1")
    report = ledger.reconcile()
    assert not report.reconciled
    assert "cash balance does not reconcile to event journal" in report.errors


def test_trade_level_pnl_attribution_and_daily_reconciliation(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=100_000)
    ledger.record_buy(fill("buy-1", 10, 100, 10, "2026-12-25T10:00:00+00:00"))
    ledger.record_buy(fill("buy-2", 10, 120, 10, "2026-12-26T10:00:00+00:00"))
    ledger.record_sell(
        event_id="sell-1",
        asset="NIFTY",
        quantity=12,
        price=130,
        brokerage=5,
        other_costs=5,
        occurred_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )

    attribution = ledger.trade_pnl_attribution()
    assert len(attribution) == 1
    assert attribution[0].event_id == "sell-1"
    assert attribution[0].asset == "NIFTY"
    assert attribution[0].realized_pnl == pytest.approx(298)
    assert attribution[0].costs == pytest.approx(10)

    daily = ledger.daily_reconciliation()
    assert [item.utc_date for item in daily] == ["2026-12-25", "2026-12-26"]
    assert daily[0].buy_count == 1
    assert daily[0].cash_flow == pytest.approx(-1_010)
    assert daily[1].buy_count == 1
    assert daily[1].sell_count == 1
    assert daily[1].realized_pnl == pytest.approx(298)
    assert daily[1].cash_flow == pytest.approx(340)
    assert all(item.reconciled for item in daily)


def test_daily_reconciliation_fails_closed_on_accounting_drift(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    import sqlite3

    with sqlite3.connect(tmp_path / "account.sqlite") as db:
        db.execute("UPDATE paper_account SET cash_balance = cash_balance - 5")
    with pytest.raises(ValueError, match="daily reconciliation blocked"):
        ledger.daily_reconciliation()



def test_exit_approval_claim_and_accounting_roll_back_together(tmp_path):
    path = tmp_path / "account.sqlite"
    ledger = PaperAccountingLedger(path, initial_cash=50_000)
    ledger.record_buy(fill("buy-atomic", 10, 100, 0, "2026-12-26T09:00:00+00:00"))
    import sqlite3

    with sqlite3.connect(path) as db:
        db.execute(
            """
            CREATE TRIGGER reject_sell_event
            BEFORE INSERT ON paper_account_events
            WHEN NEW.event_type = 'SELL'
            BEGIN
                SELECT RAISE(ABORT, 'injected sell journal failure');
            END
            """
        )
    kwargs = {
        "event_id": "sell-atomic",
        "approval_id": "approval-atomic",
        "asset": "NIFTY",
        "quantity": 5,
        "price": 110,
        "brokerage": 1,
        "other_costs": 1,
        "occurred_at": datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    }
    with pytest.raises(sqlite3.IntegrityError, match="injected sell journal failure"):
        ledger.record_sell(**kwargs)
    assert ledger.snapshot().positions == {"NIFTY": 10}
    with sqlite3.connect(path) as db:
        claim_count = db.execute(
            "SELECT COUNT(*) FROM paper_exit_approval_claims "
            "WHERE approval_id = 'approval-atomic'"
        ).fetchone()[0]
        db.execute("DROP TRIGGER reject_sell_event")
    assert claim_count == 0

    ledger.record_sell(**kwargs)
    assert ledger.snapshot().positions == {"NIFTY": 5}
    assert ledger.reconcile().reconciled


def test_buy_fill_persists_strategy_lineage_and_risk_metadata(tmp_path):
    registry = active_registry(tmp_path / "registry.sqlite")
    ledger = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=50_000,
        strategy_registry=registry,
    )
    ledger.record_buy(
        fill("lineage-fill", 5, 100, 5, "2026-12-26T09:00:00+00:00"),
        strategy_id="orb-nifty-v1",
        strategy_family="opening-range-breakout",
        planned_risk_amount=250,
        setup_tag="ORB_BREAKOUT",
    )
    reopened = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=50_000,
        strategy_registry=registry,
    )
    metadata = reopened.strategy_metadata()
    assert len(metadata) == 1
    assert metadata[0]["buy_fill_id"] == "lineage-fill"
    assert metadata[0]["approval_request_id"] == "approval-lineage-fill"
    assert metadata[0]["strategy_id"] == "orb-nifty-v1"
    assert metadata[0]["strategy_family"] == "opening-range-breakout"
    assert metadata[0]["planned_risk_amount"] == pytest.approx(250)
    assert metadata[0]["setup_tag"] == "ORB_BREAKOUT"


def test_buy_rejects_incomplete_strategy_lineage(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    with pytest.raises(ValueError, match="complete valid strategy lineage"):
        ledger.record_buy(
            fill("bad-lineage", 5, 100, 5, "2026-12-26T09:00:00+00:00"),
            strategy_id="orb-nifty-v1",
            planned_risk_amount=250,
        )
    assert ledger.snapshot().positions == {}
    assert ledger.strategy_metadata() == ()


def test_existing_accounting_database_migrates_strategy_version_column(tmp_path):
    import sqlite3

    path = tmp_path / "legacy-account.sqlite"
    with sqlite3.connect(path) as db:
        db.execute(
            """CREATE TABLE paper_trade_strategy_metadata (
                buy_fill_id TEXT PRIMARY KEY,
                approval_request_id TEXT NOT NULL,
                strategy_id TEXT NOT NULL,
                strategy_family TEXT NOT NULL,
                planned_risk_amount REAL NOT NULL,
                setup_tag TEXT NOT NULL,
                recorded_at_utc TEXT NOT NULL
            )"""
        )
    registry = active_registry(tmp_path / "registry.sqlite")
    ledger = PaperAccountingLedger(
        path, initial_cash=50_000, strategy_registry=registry
    )
    ledger.record_buy(
        fill("migrated-fill", 5, 100, 5, "2026-12-26T09:00:00+00:00"),
        strategy_id="orb-nifty-v1",
        strategy_family="opening-range-breakout",
        planned_risk_amount=100,
    )
    metadata = ledger.strategy_metadata()
    assert metadata[0]["strategy_version"] == 1



def test_accounting_rejects_strategy_buy_without_registry(tmp_path):
    ledger = PaperAccountingLedger(tmp_path / "account.sqlite", initial_cash=50_000)
    with pytest.raises(ValueError, match="registry is required"):
        ledger.record_buy(
            fill("unregistered-fill", 5, 100, 5, "2026-12-26T09:00:00+00:00"),
            strategy_id="orb-nifty-v1",
            strategy_family="opening-range-breakout",
            planned_risk_amount=100,
        )
    assert ledger.snapshot().positions == {}


def test_accounting_rejects_draft_strategy_before_buy_post(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="draft-orb",
        family="opening-range-breakout",
        name="Draft ORB",
        definition={"window": 15},
    )
    ledger = PaperAccountingLedger(
        tmp_path / "account.sqlite",
        initial_cash=50_000,
        strategy_registry=registry,
    )
    with pytest.raises(ValueError, match="not ACTIVE"):
        ledger.record_buy(
            fill("draft-fill", 5, 100, 5, "2026-12-26T09:00:00+00:00"),
            strategy_id="draft-orb",
            strategy_family="opening-range-breakout",
            planned_risk_amount=100,
        )
    assert ledger.snapshot().positions == {}
