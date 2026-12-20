from datetime import UTC, datetime, timedelta

from akhand_arth.paper_orders import PaperOrderLifecycle, SQLitePaperOrderLedger
from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint
from akhand_arth.protective_monitor import SQLiteProtectiveAudit
from akhand_arth.recovery_consistency import validate_recovery_consistency

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def build(tmp_path):
    ledger = SQLitePaperOrderLedger(tmp_path / "orders.sqlite3")
    lifecycle = PaperOrderLifecycle(ledger)
    order = lifecycle.place(proposal_id="p1", instrument="NIFTY-FUT", side="buy",
        quantity=2, stop_price=99, target_price=105, at=NOW)
    lifecycle.fill(order.order_id, quantity=2, price=100, at=NOW + timedelta(seconds=1))
    checkpoint = SQLiteProtectiveCheckpoint(tmp_path / "checkpoint.sqlite3")
    checkpoint.record(checked_at=NOW + timedelta(seconds=2), outcome="OK")
    checkpoint.record(checked_at=NOW + timedelta(seconds=3), outcome="OK")
    audit = SQLiteProtectiveAudit(tmp_path / "audit.sqlite3")
    return ledger, checkpoint, audit, order


def test_recovery_consistency_ready_when_ledgers_match(tmp_path):
    ledger, checkpoint, audit, order = build(tmp_path)
    report = validate_recovery_consistency(ledger=ledger, checkpoint=checkpoint, audit=audit)
    assert report.ready
    assert report.order_count == 1
    assert report.open_position_count == 1
    assert report.audit_event_count == 0


def test_recovery_consistency_fails_closed_when_checkpoint_requires_recovery(tmp_path):
    ledger, checkpoint, audit, _ = build(tmp_path)
    checkpoint.record(checked_at=NOW + timedelta(seconds=4), outcome="DEGRADED")
    report = validate_recovery_consistency(ledger=ledger, checkpoint=checkpoint, audit=audit)
    assert not report.ready
    assert any("recovery is still required" in issue for issue in report.issues)


def test_recovery_consistency_detects_snapshot_event_version_mismatch(tmp_path):
    ledger, checkpoint, audit, _ = build(tmp_path)
    with ledger._connect() as db:
        db.execute("DELETE FROM paper_order_events WHERE rowid=(SELECT MAX(rowid) FROM paper_order_events)")
    report = validate_recovery_consistency(ledger=ledger, checkpoint=checkpoint, audit=audit)
    assert not report.ready
    assert any("event/version mismatch" in issue for issue in report.issues)



def test_recovery_consistency_detects_orphan_audit_reference(tmp_path):
    ledger, checkpoint, audit, _ = build(tmp_path)
    from akhand_arth.protective_monitor import ProtectiveAction
    audit.record(ProtectiveAction(
        order_id="missing-order", action="ALERT", reason="unknown order",
        mark_price=None, observed_at=NOW, checked_at=NOW,
    ))
    report = validate_recovery_consistency(ledger=ledger, checkpoint=checkpoint, audit=audit)
    assert not report.ready
    assert any("unknown order" in issue for issue in report.issues)


def test_recovery_consistency_detects_audit_newer_than_checkpoint(tmp_path):
    ledger, checkpoint, audit, order = build(tmp_path)
    from akhand_arth.protective_monitor import ProtectiveAction
    audit.record(ProtectiveAction(
        order_id=order.order_id, action="MONITORED", reason="fresh mark",
        mark_price=100, observed_at=NOW + timedelta(seconds=5),
        checked_at=NOW + timedelta(seconds=5),
    ))
    report = validate_recovery_consistency(ledger=ledger, checkpoint=checkpoint, audit=audit)
    assert not report.ready
    assert any("newer than service checkpoint" in issue for issue in report.issues)
