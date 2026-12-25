import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.audit_outbox import AuditOutboxError, SqliteAuditOutbox


def test_enqueue_requires_caller_transaction_and_survives_restart(tmp_path):
    path = tmp_path / "audit.db"
    db = sqlite3.connect(path, isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    with pytest.raises(AuditOutboxError, match="caller-owned"):
        outbox.enqueue_in_transaction({"action": "submitted"})
    db.execute("BEGIN IMMEDIATE")
    event_id = outbox.enqueue_in_transaction(
        {"action": "submitted", "proposal_id": "p1"}, event_id="evt-1"
    )
    db.execute("COMMIT")
    db.close()

    restarted = sqlite3.connect(path, isolation_level=None)
    queue = SqliteAuditOutbox(restarted)
    claimed = queue.claim()
    assert claimed == [{
        "event_id": event_id,
        "event": {"action": "submitted", "proposal_id": "p1"},
        "attempts": 1,
    }]
    restarted.close()


def test_enqueue_rolls_back_with_paper_transaction(tmp_path):
    db = sqlite3.connect(tmp_path / "rollback.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "submitted"}, event_id="evt-rollback")
    db.execute("ROLLBACK")
    assert queue.pending_count() == 0
    db.close()


def test_duplicate_event_id_is_rejected(tmp_path):
    db = sqlite3.connect(tmp_path / "duplicate.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "one"}, event_id="same")
    with pytest.raises(AuditOutboxError, match="duplicate"):
        queue.enqueue_in_transaction({"action": "two"}, event_id="same")
    db.execute("ROLLBACK")
    db.close()


def test_claim_lease_prevents_duplicate_claim_until_expiry(tmp_path):
    db = sqlite3.connect(tmp_path / "lease.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    now = datetime(2026, 12, 25, tzinfo=UTC)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "x"}, event_id="evt", created_at=now)
    db.execute("COMMIT")
    assert queue.claim(now=now)
    assert queue.claim(now=now) == []
    assert queue.claim(now=now + timedelta(seconds=31))[0]["attempts"] == 2
    db.close()


def test_failed_delivery_can_be_released_and_retried(tmp_path):
    db = sqlite3.connect(tmp_path / "retry.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "fill"}, event_id="evt")
    db.execute("COMMIT")
    queue.claim()
    queue.release("evt", "temporary sink failure")
    assert queue.claim()[0]["event_id"] == "evt"
    db.close()


def test_acknowledgement_is_idempotency_guarded(tmp_path):
    db = sqlite3.connect(tmp_path / "ack.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "closed"}, event_id="evt")
    db.execute("COMMIT")
    with pytest.raises(AuditOutboxError, match="unknown or already"):
        queue.acknowledge("evt")
    assert queue.pending_count() == 1
    assert queue.claim()[0]["event_id"] == "evt"
    queue.acknowledge("evt")
    assert queue.pending_count() == 0
    with pytest.raises(AuditOutboxError, match="unknown or already"):
        queue.acknowledge("evt")
    db.close()


def test_unclaimed_event_cannot_be_acknowledged(tmp_path):
    db = sqlite3.connect(tmp_path / "unclaimed.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "submitted"}, event_id="evt-unclaimed")
    db.execute("COMMIT")
    with pytest.raises(AuditOutboxError, match="unknown or already"):
        queue.acknowledge("evt-unclaimed")
    assert queue.pending_count() == 1
    db.close()


def test_non_finite_and_naive_timestamps_fail_closed(tmp_path):
    db = sqlite3.connect(tmp_path / "invalid.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(AuditOutboxError, match="finite JSON"):
        queue.enqueue_in_transaction({"value": float("nan")})
    with pytest.raises(AuditOutboxError, match="timezone-aware"):
        queue.enqueue_in_transaction({"action": "x"}, created_at=datetime(2026, 12, 25))
    db.execute("ROLLBACK")
    db.close()
