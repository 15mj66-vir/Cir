import sqlite3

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
