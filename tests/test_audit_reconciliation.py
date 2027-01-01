from akhand_arth.audit_reconciliation import reconcile_audit_records


def _row(event_id, event, delivered_at=None):
    return {"event_id": event_id, "event": event, "delivered_at": delivered_at}


def _entry(event_id, event):
    return {
        "event_id": event_id,
        "action": event["action"],
        "entity": event["entity"],
        "actor": event.get("actor", "system"),
        "detail": event.get("detail", {}),
    }


def test_reconciliation_accepts_pending_outbox_event_not_yet_written():
    event = {"action": "fill", "entity": "paper-1", "actor": "paper", "detail": {"units": 2}}
    report = reconcile_audit_records(
        [_row("evt-1", event)], [], audit_chain_valid=True
    )

    assert report["status"] == "consistent"
    assert report["pending_not_yet_audited"] == ["evt-1"]
    assert report["repair_performed"] is False


def test_reconciliation_detects_crash_after_sink_append_before_outbox_ack():
    event = {"action": "fill", "entity": "paper-1", "actor": "paper", "detail": {"units": 2}}
    report = reconcile_audit_records(
        [_row("evt-1", event, delivered_at=None)],
        [_entry("evt-1", event)],
        audit_chain_valid=True,
    )

    assert report["status"] == "consistent"
    assert report["pending_not_yet_audited"] == []
    assert report["delivered_but_missing_from_audit"] == []


def test_reconciliation_detects_delivered_outbox_event_missing_from_audit():
    event = {"action": "closed", "entity": "paper-1", "detail": {"pnl": -10}}
    report = reconcile_audit_records(
        [_row("evt-2", event, delivered_at="2026-12-27T00:00:00+00:00")],
        [],
        audit_chain_valid=True,
    )

    assert report["status"] == "mismatch"
    assert report["delivered_but_missing_from_audit"] == ["evt-2"]


def test_reconciliation_detects_event_id_payload_conflict():
    expected = {"action": "fill", "entity": "paper-1", "detail": {"units": 2}}
    altered = {"action": "fill", "entity": "paper-1", "detail": {"units": 3}}
    report = reconcile_audit_records(
        [_row("evt-3", expected)], [_entry("evt-3", altered)],
        audit_chain_valid=True,
    )

    assert report["status"] == "mismatch"
    assert report["payload_conflicts"] == ["evt-3"]


def test_reconciliation_detects_duplicate_and_orphan_audit_ids():
    event = {"action": "fill", "entity": "paper-1"}
    report = reconcile_audit_records(
        [_row("evt-4", event)],
        [_entry("evt-4", event), _entry("evt-4", event), _entry("orphan", event)],
        audit_chain_valid=True,
    )

    assert report["status"] == "mismatch"
    assert report["duplicate_audit_event_ids"] == ["evt-4"]
    assert report["audit_events_without_outbox"] == ["orphan"]


def test_reconciliation_fails_when_hash_chain_is_invalid():
    report = reconcile_audit_records([], [], audit_chain_valid=False)

    assert report["status"] == "mismatch"
    assert report["audit_chain_valid"] is False


def test_reconciliation_flags_orphan_audit_event_without_other_mismatches():
    event = {"action": "manual_note", "entity": "paper", "detail": {"note": "legacy"}}
    report = reconcile_audit_records(
        [], [_entry("orphan-only", event)], audit_chain_valid=True
    )

    assert report["status"] == "mismatch"
    assert report["audit_events_without_outbox"] == ["orphan-only"]
