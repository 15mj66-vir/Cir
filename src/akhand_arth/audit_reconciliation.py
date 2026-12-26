"""Read-only consistency checks between the durable outbox and JSONL audit entries."""
from __future__ import annotations

from collections import Counter
from typing import Any


def reconcile_audit_records(
    outbox_rows: list[dict[str, Any]],
    audit_entries: list[dict[str, Any]],
    *,
    audit_chain_valid: bool,
) -> dict[str, Any]:
    """Compare event identity and immutable payloads without repairing either store."""
    outbox_by_id: dict[str, dict[str, Any]] = {}
    duplicate_outbox: list[str] = []
    for row in outbox_rows:
        event_id = row.get("event_id")
        if not isinstance(event_id, str) or not event_id:
            continue
        if event_id in outbox_by_id:
            duplicate_outbox.append(event_id)
        else:
            outbox_by_id[event_id] = row

    audit_counts = Counter(
        entry.get("event_id")
        for entry in audit_entries
        if isinstance(entry.get("event_id"), str) and entry.get("event_id")
    )
    audit_by_id = {
        entry["event_id"]: entry
        for entry in audit_entries
        if isinstance(entry.get("event_id"), str) and entry.get("event_id")
    }
    duplicate_audit = sorted(
        event_id for event_id, count in audit_counts.items() if count > 1
    )

    missing_pending: list[str] = []
    missing_delivered: list[str] = []
    payload_conflicts: list[str] = []
    for event_id, row in outbox_by_id.items():
        entry = audit_by_id.get(event_id)
        if entry is None:
            if row.get("delivered_at") is None:
                missing_pending.append(event_id)
            else:
                missing_delivered.append(event_id)
            continue
        event = row.get("event")
        if not isinstance(event, dict):
            payload_conflicts.append(event_id)
            continue
        expected_detail = event.get("detail", {})
        if not isinstance(expected_detail, dict):
            expected_detail = None
        if (
            entry.get("action") != event.get("action")
            or entry.get("entity") != event.get("entity")
            or entry.get("actor", "system") != event.get("actor", "system")
            or entry.get("detail", {}) != expected_detail
        ):
            payload_conflicts.append(event_id)

    orphan_audit = sorted(set(audit_by_id) - set(outbox_by_id))
    healthy = (
        audit_chain_valid
        and not duplicate_outbox
        and not duplicate_audit
        and not missing_delivered
        and not payload_conflicts
        and not orphan_audit
    )
    return {
        "status": "consistent" if healthy else "mismatch",
        "audit_chain_valid": audit_chain_valid,
        "outbox_events": len(outbox_rows),
        "audit_events_with_ids": sum(audit_counts.values()),
        "pending_not_yet_audited": sorted(missing_pending),
        "delivered_but_missing_from_audit": sorted(missing_delivered),
        "payload_conflicts": sorted(set(payload_conflicts)),
        "duplicate_outbox_event_ids": sorted(set(duplicate_outbox)),
        "duplicate_audit_event_ids": duplicate_audit,
        "audit_events_without_outbox": orphan_audit,
        "repair_performed": False,
    }


def test_reconciliation_flags_orphan_audit_event_without_other_mismatches():
    event = {"action": "manual_note", "entity": "paper", "detail": {"note": "legacy"}}
    report = reconcile_audit_records(
        [], [_entry("orphan-only", event)], audit_chain_valid=True
    )

    assert report["status"] == "mismatch"
    assert report["audit_events_without_outbox"] == ["orphan-only"]
