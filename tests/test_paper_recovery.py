import sqlite3
from datetime import UTC, datetime
from types import SimpleNamespace

from akhand_arth.paper_accounting import PaperAccountingLedger
from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_continuous_monitor import PaperMonitorReport
from akhand_arth.paper_kill_switch import PaperKillSwitchController
from akhand_arth.paper_recovery import inspect_paper_recovery
from akhand_arth.paper_trade_lifecycle import PaperTradeLifecycle


def setup_recovery(tmp_path):
    accounting = PaperAccountingLedger(
        tmp_path / "account.sqlite", initial_cash=20_000
    )
    kill_switch = PaperKillSwitchController(tmp_path / "kill.sqlite")
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    PaperTradeLifecycle(
        kill_switch=kill_switch, accounting=accounting, audit_trail=audit
    )
    audit.append("startup-check", "PAPER_STARTUP_CHECK", {"mode": "paper_only"})
    return accounting, kill_switch, audit


def test_clean_restart_state_is_ready_and_read_only(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    before = audit.verify().event_count
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "READY"
    assert report.accounting_reconciled
    assert report.position_reconciled
    assert report.trade_attribution_reconciled
    assert report.kill_switch_state == "ARMED"
    assert report.audit_valid
    assert report.in_progress_approval_ids == ()
    assert audit.verify().event_count == before


def test_in_progress_claim_after_crash_blocks_without_auto_release(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    with sqlite3.connect(accounting.database_path) as db:
        db.execute(
            "INSERT INTO paper_lifecycle_approvals VALUES (?, 'IN_PROGRESS')",
            ("approval-crash-window",),
        )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert report.in_progress_approval_ids == ("approval-crash-window",)
    with sqlite3.connect(accounting.database_path) as db:
        row = db.execute(
            "SELECT status FROM paper_lifecycle_approvals WHERE request_id = ?",
            ("approval-crash-window",),
        ).fetchone()
    assert row == ("IN_PROGRESS",)


def test_accounting_drift_blocks_restart(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    with sqlite3.connect(accounting.database_path) as db:
        db.execute(
            "UPDATE paper_account SET cash_balance = cash_balance - 1 "
            "WHERE singleton = 1"
        )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert not report.accounting_reconciled
    assert any("cash balance" in item for item in report.errors)


def test_tampered_audit_chain_blocks_restart(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    with sqlite3.connect(audit.database_path) as db:
        db.execute(
            "UPDATE paper_audit_events SET payload_json = ? WHERE event_id = ?",
            ('{"mode":"changed"}', "startup-check"),
        )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert not report.audit_valid
    assert any("audit verification failed" in item for item in report.errors)


def test_latched_kill_switch_requires_explicit_recovery(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    kill_switch.evaluate(
        PaperMonitorReport(
            monitor_id="m1",
            observed_at_utc="2026-12-26T10:00:00+00:00",
            status="BLOCKED",
            previous_status=None,
            transition="INITIAL",
            alerts=("restart recovery test",),
            total_equity=20_000.0,
            cash_fraction=1.0,
            capital_utilization_fraction=0.0,
            current_drawdown_fraction=0.02,
            risk_allowed=False,
            guardian_allowed=False,
            accounting_reconciled=True,
        ),
        event_id="breach",
    )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "RECOVERY_REQUIRED"
    assert report.kill_switch_state == "BLOCKED"


def test_missing_audit_trail_fails_closed(tmp_path):
    accounting, kill_switch, _ = setup_recovery(tmp_path)
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=None
    )
    assert report.status == "BLOCKED"
    assert not report.audit_configured



def test_exit_accounting_without_audit_outcome_blocks_restart(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    accounting.record_buy(
        SimpleNamespace(
            execution_mode="paper_only",
            live_order_submitted=False,
            fill_id="seed-buy",
            approval_request_id="seed-approval",
            asset="NIFTY",
            quantity=5,
            fill_price=100.0,
            notional=500.0,
            total_costs=0.0,
            slippage_cost=0.0,
            brokerage=0.0,
            other_costs=0.0,
            filled_at_utc="2026-12-26T09:00:00+00:00",
        )
    )
    accounting.record_sell(
        event_id="exit-event-without-audit",
        approval_id="exit-approval-without-audit",
        asset="NIFTY",
        quantity=5,
        price=101.0,
        brokerage=0.0,
        other_costs=0.0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert report.consumed_exit_approval_count == 1
    assert any("no matching audit outcome" in item for item in report.errors)



def test_position_lot_drift_blocks_restart_even_when_cash_reconciles(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    accounting.record_buy(
        SimpleNamespace(
            execution_mode="paper_only",
            live_order_submitted=False,
            fill_id="position-drift-buy",
            approval_request_id="position-drift-approval",
            asset="NIFTY",
            quantity=10,
            fill_price=100.0,
            notional=1_000.0,
            total_costs=0.0,
            slippage_cost=0.0,
            brokerage=0.0,
            other_costs=0.0,
            filled_at_utc="2026-12-26T09:00:00+00:00",
        )
    )
    with sqlite3.connect(accounting.database_path) as db:
        db.execute(
            "UPDATE paper_lots SET unit_cost = 101 "
            "WHERE lot_id = 'position-drift-buy'"
        )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert report.accounting_reconciled
    assert not report.position_reconciled
    assert any("unit cost mismatch" in item for item in report.errors)



def test_realized_trade_attribution_drift_blocks_restart(tmp_path):
    accounting, kill_switch, audit = setup_recovery(tmp_path)
    accounting.record_buy(
        SimpleNamespace(
            execution_mode="paper_only",
            live_order_submitted=False,
            fill_id="attribution-buy",
            approval_request_id="attribution-approval",
            asset="NIFTY",
            quantity=5,
            fill_price=100.0,
            notional=500.0,
            total_costs=0.0,
            slippage_cost=0.0,
            brokerage=0.0,
            other_costs=0.0,
            filled_at_utc="2026-12-26T09:00:00+00:00",
        )
    )
    accounting.record_sell(
        event_id="attribution-sell",
        asset="NIFTY",
        quantity=5,
        price=110.0,
        brokerage=0.0,
        other_costs=0.0,
        occurred_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    with sqlite3.connect(accounting.database_path) as db:
        db.execute(
            "UPDATE paper_account_events SET realized_pnl = realized_pnl + 1 "
            "WHERE event_id = 'attribution-sell'"
        )
    report = inspect_paper_recovery(
        accounting=accounting, kill_switch=kill_switch, audit_trail=audit
    )
    assert report.status == "BLOCKED"
    assert not report.trade_attribution_reconciled
    assert any("trade attribution reconciliation failed" in item for item in report.errors)
