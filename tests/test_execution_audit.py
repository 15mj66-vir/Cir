from datetime import UTC, datetime

import sqlite3
import pytest

from akhand_arth.execution_audit import ExecutionAuditError, SQLiteExecutionAudit

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_audit_chain_appends_and_verifies_across_restart(tmp_path):
    path = tmp_path / "audit.sqlite3"
    first = SQLiteExecutionAudit(path)
    first.append(occurred_at=NOW, event_type="proposal_decision",
                 proposal_id="p-1", payload={"allowed": False, "reason": "risk veto"})
    restarted = SQLiteExecutionAudit(path)
    restarted.append(occurred_at=NOW, event_type="paper_fill",
                     proposal_id="p-2", payload={"simulated": True})
    assert restarted.verify()
    events = restarted.list_events()
    assert len(events) == 2
    assert events[1]["previous_hash"] == events[0]["event_hash"]


def test_audit_rejects_naive_timestamp_and_non_json_payload(tmp_path):
    audit = SQLiteExecutionAudit(tmp_path / "audit.sqlite3")
    with pytest.raises(ExecutionAuditError, match="timezone-aware"):
        audit.append(occurred_at=datetime(2026, 12, 20), event_type="decision",
                     proposal_id="p", payload={})
    with pytest.raises(ExecutionAuditError, match="JSON serializable"):
        audit.append(occurred_at=NOW, event_type="decision",
                     proposal_id="p", payload={"bad": object()})


def test_audit_verification_detects_payload_tampering(tmp_path):
    path = tmp_path / "audit.sqlite3"
    audit = SQLiteExecutionAudit(path)
    audit.append(occurred_at=NOW, event_type="decision",
                 proposal_id="p-1", payload={"allowed": True})
    with sqlite3.connect(path) as db:
        db.execute("UPDATE execution_audit_events SET payload_json='{}' WHERE sequence=1")
    assert not audit.verify()
