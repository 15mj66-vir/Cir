import sqlite3
from datetime import UTC, datetime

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



def test_audit_refuses_to_extend_a_tampered_chain(tmp_path):
    path = tmp_path / "audit.sqlite3"
    audit = SQLiteExecutionAudit(path)
    audit.append(
        occurred_at=NOW,
        event_type="decision",
        proposal_id="p-1",
        payload={"allowed": True},
    )
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE execution_audit_events SET payload_json=? WHERE sequence=1",
            ('{"allowed":false}',),
        )
    with pytest.raises(ExecutionAuditError, match="chain integrity"):
        audit.append(
            occurred_at=NOW,
            event_type="paper_fill",
            proposal_id="p-2",
            payload={"simulated": True},
        )
    with sqlite3.connect(path) as db:
        assert db.execute(
            "SELECT COUNT(*) FROM execution_audit_events"
        ).fetchone()[0] == 1


def test_concurrent_audit_appends_keep_a_valid_contiguous_chain(tmp_path):
    from concurrent.futures import ThreadPoolExecutor

    path = tmp_path / "concurrent-audit.sqlite3"
    audit = SQLiteExecutionAudit(path)

    def append_event(index):
        return audit.append(
            occurred_at=NOW,
            event_type="concurrent_decision",
            proposal_id=f"proposal-{index}",
            payload={"index": index},
        )

    with ThreadPoolExecutor(max_workers=8) as pool:
        hashes = list(pool.map(append_event, range(24)))

    assert len(set(hashes)) == 24
    assert audit.verify()
    events = audit.list_events()
    assert len(events) == 24
    assert [event["sequence"] for event in events] == list(range(1, 25))
    assert events[0]["previous_hash"] == SQLiteExecutionAudit.GENESIS
    assert all(
        events[index]["previous_hash"] == events[index - 1]["event_hash"]
        for index in range(1, len(events))
    )
