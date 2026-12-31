import sqlite3
from datetime import UTC, datetime

import pytest

from akhand_arth.audit_outbox import AuditOutboxError, SqliteAuditOutbox


def make_outbox():
    connection = sqlite3.connect(":memory:")
    return connection, SqliteAuditOutbox(connection)


def test_outbox_requires_caller_transaction_and_validates_enqueue_inputs():
    connection, outbox = make_outbox()
    with pytest.raises(AuditOutboxError, match="active caller-owned transaction"):
        outbox.enqueue_in_transaction("event-1", {"kind": "test"})

    connection.execute("BEGIN")
    with pytest.raises(AuditOutboxError, match="event_id is required"):
        outbox.enqueue_in_transaction(" ", {"kind": "test"})
    with pytest.raises(AuditOutboxError, match="payload must be an object"):
        outbox.enqueue_in_transaction("event-1", [])
    with pytest.raises(AuditOutboxError, match="must be a datetime"):
        outbox.enqueue_in_transaction("event-1", {}, created_at="now")
    with pytest.raises(AuditOutboxError, match="timezone-aware"):
        outbox.enqueue_in_transaction("event-1", {}, created_at=datetime(2026, 12, 30))
    with pytest.raises(AuditOutboxError, match="finite JSON data"):
        outbox.enqueue_in_transaction("event-1", {"bad": float("nan")})
    with pytest.raises(AuditOutboxError, match="finite JSON data"):
        outbox.enqueue_in_transaction("event-1", {"bad": object()})

    outbox.enqueue_in_transaction("event-1", {"kind": "test"})
    connection.commit()
    assert [event.event_id for event in outbox.pending()] == ["event-1"]
    assert outbox.connection is connection
    outbox.close()  # the connection is borrowed, not owned
    assert connection.execute("SELECT 1").fetchone() == (1,)
    connection.close()


def test_outbox_rejects_incompatible_existing_schema():
    connection = sqlite3.connect(":memory:")
    connection.execute(
        "CREATE TABLE audit_outbox (event_id TEXT, payload TEXT, created_at TEXT)"
    )
    with pytest.raises(AuditOutboxError, match="schema is corrupt or incompatible"):
        SqliteAuditOutbox(connection)
    connection.close()


def test_outbox_duplicate_event_is_idempotent_but_payload_bound():
    connection, outbox = make_outbox()
    connection.execute("BEGIN")
    outbox.enqueue_in_transaction("same", {"value": 1})
    outbox.enqueue_in_transaction("same", {"value": 1})
    with pytest.raises(AuditOutboxError, match="different payload"):
        outbox.enqueue_in_transaction("same", {"value": 2})
    connection.commit()
    events = outbox.pending()
    assert len(events) == 1
    assert events[0].payload == {"value": 1}
    connection.close()


@pytest.mark.parametrize("limit", [True, 0, 1001, "2"])
def test_outbox_pending_rejects_invalid_limits(limit):
    connection, outbox = make_outbox()
    with pytest.raises(AuditOutboxError, match="limit must be an integer"):
        outbox.pending(limit)
    connection.close()


@pytest.mark.parametrize(
    "raw",
    [
        "{broken",
        "[]",
        '{"value": NaN}',
        '{"value": 1e999}',
        '{"value": 1, "value": 2}',
    ],
)
def test_outbox_pending_rejects_corrupt_persisted_payload(raw):
    connection, outbox = make_outbox()
    connection.execute("BEGIN")
    outbox.enqueue_in_transaction("event-1", {"safe": True})
    connection.commit()
    connection.execute(
        "UPDATE audit_outbox SET payload = ? WHERE event_id = ?",
        (raw, "event-1"),
    )
    with pytest.raises(AuditOutboxError):
        outbox.pending()
    connection.close()


def test_outbox_delivery_attempt_and_acknowledgement_lifecycle():
    connection, outbox = make_outbox()
    connection.execute("BEGIN")
    outbox.enqueue_in_transaction("event-1", {"kind": "fill"})
    connection.commit()

    with pytest.raises(AuditOutboxError, match="event_id is required"):
        outbox.record_delivery_attempt("")
    with pytest.raises(AuditOutboxError, match="delivery error must be text"):
        outbox.record_delivery_attempt("event-1", error=3)
    outbox.record_delivery_attempt("event-1", "temporary sink failure")
    pending = outbox.pending()
    assert pending[0].attempts == 1

    with pytest.raises(AuditOutboxError, match="timezone-aware"):
        outbox.mark_delivered("event-1", delivered_at=datetime(2026, 12, 30))
    outbox.mark_delivered("event-1", delivered_at=datetime.now(UTC))
    assert outbox.pending() == []
    with pytest.raises(AuditOutboxError, match="pending outbox event was not found"):
        outbox.mark_delivered("event-1")
    with pytest.raises(AuditOutboxError, match="pending outbox event was not found"):
        outbox.record_delivery_attempt("event-1")
    connection.close()
