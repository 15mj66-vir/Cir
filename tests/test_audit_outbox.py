import sqlite3
from datetime import UTC, datetime

import pytest

from akhand_arth.audit_outbox import AuditOutboxError, SqliteAuditOutbox

NOW = datetime(2026, 12, 26, 17, 15, tzinfo=UTC)


def test_enqueue_is_atomic_with_paper_state_and_survives_restart(tmp_path):
    path = tmp_path / "paper.db"
    db = sqlite3.connect(path, isolation_level=None)
    db.execute("CREATE TABLE paper_state (id INTEGER PRIMARY KEY, body TEXT NOT NULL)")
    outbox = SqliteAuditOutbox(db)

    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO paper_state VALUES (1, 'open')")
    outbox.enqueue_in_transaction("evt-1", {"action": "submitted"}, created_at=NOW)
    db.execute("COMMIT")
    db.close()

    reopened = sqlite3.connect(path, isolation_level=None)
    restored = SqliteAuditOutbox(reopened)
    events = restored.pending()
    assert [(event.event_id, event.payload) for event in events] == [
        ("evt-1", {"action": "submitted"})
    ]
    assert reopened.execute("SELECT body FROM paper_state").fetchone()[0] == "open"
    reopened.close()


def test_outbox_event_rolls_back_with_paper_state(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    db.execute("CREATE TABLE paper_state (id INTEGER PRIMARY KEY)")
    outbox = SqliteAuditOutbox(db)

    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO paper_state VALUES (1)")
    outbox.enqueue_in_transaction("evt-rollback", {"action": "fill"}, created_at=NOW)
    db.execute("ROLLBACK")

    assert outbox.pending() == []
    assert db.execute("SELECT COUNT(*) FROM paper_state").fetchone()[0] == 0
    db.close()


def test_enqueue_is_idempotent_but_event_id_cannot_be_rebound(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "cancel"}, created_at=NOW)
    outbox.enqueue_in_transaction("evt-1", {"action": "cancel"}, created_at=NOW)
    with pytest.raises(AuditOutboxError, match="different payload"):
        outbox.enqueue_in_transaction("evt-1", {"action": "close"}, created_at=NOW)
    db.execute("ROLLBACK")
    db.close()


def test_enqueue_requires_caller_transaction_and_aware_timestamp(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    with pytest.raises(AuditOutboxError, match="caller-owned"):
        outbox.enqueue_in_transaction("evt-1", {"action": "fill"}, created_at=NOW)
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(AuditOutboxError, match="timezone-aware"):
        outbox.enqueue_in_transaction(
            "evt-1", {"action": "fill"}, created_at=datetime(2026, 12, 26)
        )
    db.execute("ROLLBACK")
    db.close()


def test_non_finite_payload_is_rejected_without_partial_insert(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(AuditOutboxError, match="finite JSON"):
        outbox.enqueue_in_transaction("evt-1", {"price": float("nan")}, created_at=NOW)
    db.execute("ROLLBACK")
    assert outbox.pending() == []
    db.close()


def test_attempts_remain_pending_until_delivery_is_marked(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "partial_fill"}, created_at=NOW)
    db.execute("COMMIT")

    outbox.record_delivery_attempt("evt-1", "temporary sink outage")
    pending = outbox.pending()
    assert len(pending) == 1
    assert pending[0].attempts == 1
    assert outbox.pending()[0].payload == {"action": "partial_fill"}

    outbox.mark_delivered("evt-1", delivered_at=NOW)
    assert outbox.pending() == []
    db.close()


def test_pending_limit_is_validated(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    for value in (0, -1, 1001, True, 1.5):
        with pytest.raises(AuditOutboxError, match="limit"):
            outbox.pending(value)
    db.close()


def test_incompatible_existing_outbox_schema_fails_closed(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    db.execute("CREATE TABLE audit_outbox (event_id TEXT PRIMARY KEY, payload TEXT)")
    with pytest.raises(AuditOutboxError, match="schema is corrupt"):
        SqliteAuditOutbox(db)
    db.close()


def test_outbox_exposes_exact_borrowed_connection(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    assert outbox.connection is db
    db.close()


def test_close_does_not_close_borrowed_connection(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    outbox.close()
    db.execute("SELECT 1").fetchone()
    db.close()


@pytest.mark.parametrize(
    "raw_payload",
    [
        "{broken",
        "[]",
        "null",
        '"text"',
        '{"price":NaN}',
        '{"price":Infinity}',
        '{"price":-Infinity}',
        '{"price":1e999}',
    ],
)
def test_corrupt_or_non_object_persisted_payload_fails_closed(tmp_path, raw_payload):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")
    db.execute("UPDATE audit_outbox SET payload = ? WHERE event_id = 'evt-1'", (raw_payload,))
    with pytest.raises(AuditOutboxError, match="payload is corrupt"):
        outbox.pending()
    db.close()


@pytest.mark.parametrize("bad_error", [1, False, [], {}])
def test_delivery_attempt_rejects_non_text_error(tmp_path, bad_error):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")

    with pytest.raises(AuditOutboxError, match="delivery error must be text"):
        outbox.record_delivery_attempt("evt-1", bad_error)

    assert outbox.pending()[0].attempts == 0
    db.close()


@pytest.mark.parametrize("event_id", ["", "   ", None, 1])
def test_mark_delivered_rejects_invalid_event_id(tmp_path, event_id):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    with pytest.raises(AuditOutboxError, match="event_id is required"):
        outbox.mark_delivered(event_id)
    db.close()


@pytest.mark.parametrize("delivered_at", ["2026-12-26T17:15:00+00:00", 1, object()])
def test_mark_delivered_rejects_non_datetime_timestamp(tmp_path, delivered_at):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    with pytest.raises(AuditOutboxError, match="must be a datetime"):
        outbox.mark_delivered("evt-1", delivered_at=delivered_at)
    db.close()


def test_pending_rejects_duplicate_json_object_keys(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")
    db.execute(
        "UPDATE audit_outbox SET payload = ? WHERE event_id = 'evt-1'",
        ('{"action":"fill","action":"cancel"}',),
    )

    with pytest.raises(AuditOutboxError, match="payload is corrupt"):
        outbox.pending()

    db.close()


def test_outbox_initialization_rejects_active_caller_transaction_without_rollback(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    db.execute("CREATE TABLE caller_state (id INTEGER PRIMARY KEY, value TEXT NOT NULL)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_state VALUES (1, 'pending')")

    with pytest.raises(AuditOutboxError, match="idle connection"):
        SqliteAuditOutbox(db)

    assert db.in_transaction
    db.execute("COMMIT")
    assert db.execute("SELECT value FROM caller_state WHERE id = 1").fetchone() == (
        "pending",
    )
    assert db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'audit_outbox'"
    ).fetchone() is None
    db.close()


@pytest.mark.parametrize(
    "table_sql",
    [
        """CREATE TABLE audit_outbox (
            event_id TEXT, payload TEXT NOT NULL, created_at TEXT NOT NULL,
            delivered_at TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT
        )""",
        """CREATE TABLE audit_outbox (
            event_id TEXT PRIMARY KEY, payload TEXT NOT NULL, created_at TEXT NOT NULL,
            delivered_at TEXT, attempts INTEGER NOT NULL DEFAULT 0, last_error TEXT
        )""",
    ],
)
def test_outbox_rejects_same_columns_with_missing_primary_key_or_attempts_check(
    tmp_path, table_sql
):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    db.execute(table_sql)

    with pytest.raises(AuditOutboxError, match="schema is corrupt"):
        SqliteAuditOutbox(db)

    db.close()


@pytest.mark.parametrize("event_id", ["", "   ", None, 1])
def test_record_delivery_attempt_rejects_invalid_event_id_without_mutation(tmp_path, event_id):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-1", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")

    with pytest.raises(AuditOutboxError, match="event_id is required"):
        outbox.record_delivery_attempt(event_id, "temporary failure")

    assert outbox.pending()[0].attempts == 0
    db.close()


@pytest.mark.parametrize("created_at", ["2026-12-30T00:00:00+00:00", 1, object()])
def test_enqueue_rejects_non_datetime_timestamp_without_mutation(tmp_path, created_at):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")

    with pytest.raises(AuditOutboxError, match="event timestamp must be a datetime"):
        outbox.enqueue_in_transaction("evt-invalid-time", {"action": "fill"}, created_at=created_at)

    assert db.in_transaction
    assert db.execute("SELECT COUNT(*) FROM audit_outbox").fetchone() == (0,)
    db.execute("ROLLBACK")
    db.close()


def test_delivered_event_cannot_record_another_delivery_attempt(tmp_path):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-delivered", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")

    outbox.mark_delivered("evt-delivered", delivered_at=NOW)
    with pytest.raises(AuditOutboxError, match="pending outbox event was not found"):
        outbox.record_delivery_attempt("evt-delivered", "late retry")

    assert outbox.pending() == []
    assert db.execute(
        "SELECT attempts, last_error FROM audit_outbox WHERE event_id = ?",
        ("evt-delivered",),
    ).fetchone() == (0, None)
    db.close()


@pytest.mark.parametrize("attempts", ["corrupt", -1, 1.5])
def test_pending_rejects_corrupt_delivery_attempt_count(tmp_path, attempts):
    db = sqlite3.connect(tmp_path / "paper.db", isolation_level=None)
    outbox = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    outbox.enqueue_in_transaction("evt-corrupt-attempts", {"action": "fill"}, created_at=NOW)
    db.execute("COMMIT")
    # Simulate on-disk corruption that bypassed the table CHECK constraint.
    # SQLite enforces CHECK constraints on ordinary writes, so disable only for
    # this deliberately corrupted fixture and restore enforcement immediately.
    db.execute("PRAGMA ignore_check_constraints = ON")
    db.execute(
        "UPDATE audit_outbox SET attempts = ? WHERE event_id = ?",
        (attempts, "evt-corrupt-attempts"),
    )
    db.execute("PRAGMA ignore_check_constraints = OFF")

    with pytest.raises(AuditOutboxError, match="attempt count is corrupt"):
        outbox.pending()

    db.close()
