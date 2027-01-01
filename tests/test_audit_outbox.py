import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.audit import AuditLog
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
    assert len(claimed) == 1
    assert claimed[0]["event_id"] == event_id
    assert claimed[0]["event"] == {"action": "submitted", "proposal_id": "p1"}
    assert claimed[0]["attempts"] == 1
    assert claimed[0]["lease_token"]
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
    reclaimed = queue.claim(now=now + timedelta(seconds=31))[0]
    assert reclaimed["attempts"] == 2
    assert reclaimed["lease_token"]
    db.close()


def test_failed_delivery_can_be_released_and_retried(tmp_path):
    db = sqlite3.connect(tmp_path / "retry.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "fill"}, event_id="evt")
    db.execute("COMMIT")
    claimed = queue.claim()[0]
    queue.release("evt", claimed["lease_token"], "temporary sink failure")
    retried = queue.claim()[0]
    assert retried["event_id"] == "evt"
    assert retried["lease_token"] != claimed["lease_token"]
    db.close()


def test_acknowledgement_is_idempotency_guarded(tmp_path):
    db = sqlite3.connect(tmp_path / "ack.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "closed"}, event_id="evt")
    db.execute("COMMIT")
    with pytest.raises(AuditOutboxError, match="unknown, stale, or already"):
        queue.acknowledge("evt", lease_token="not-claimed")
    assert queue.pending_count() == 1
    claimed = queue.claim()[0]
    assert claimed["event_id"] == "evt"
    queue.acknowledge("evt", lease_token=claimed["lease_token"])
    assert queue.pending_count() == 0
    with pytest.raises(AuditOutboxError, match="unknown, stale, or already"):
        queue.acknowledge("evt", lease_token=claimed["lease_token"])
    db.close()


def test_unclaimed_event_cannot_be_acknowledged(tmp_path):
    db = sqlite3.connect(tmp_path / "unclaimed.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "submitted"}, event_id="evt-unclaimed")
    db.execute("COMMIT")
    with pytest.raises(AuditOutboxError, match="unknown, stale, or already"):
        queue.acknowledge("evt-unclaimed", lease_token="never-claimed")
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


def test_expired_lease_fences_stale_acknowledgement_and_release(tmp_path):
    db = sqlite3.connect(tmp_path / "fence.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    now = datetime(2026, 12, 25, tzinfo=UTC)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "fill"}, event_id="evt", created_at=now)
    db.execute("COMMIT")
    stale = queue.claim(now=now, lease=timedelta(seconds=5))[0]
    current = queue.claim(now=now + timedelta(seconds=6))[0]
    assert current["lease_token"] != stale["lease_token"]
    with pytest.raises(AuditOutboxError, match="stale"):
        queue.acknowledge(
            "evt", lease_token=stale["lease_token"], now=now + timedelta(seconds=7)
        )
    with pytest.raises(AuditOutboxError, match="stale"):
        queue.release(
            "evt", stale["lease_token"], "late worker", now=now + timedelta(seconds=7)
        )
    assert queue.pending_count() == 1
    queue.acknowledge(
        "evt", lease_token=current["lease_token"], now=now + timedelta(seconds=7)
    )
    assert queue.pending_count() == 0
    db.close()


def test_existing_outbox_schema_migrates_lease_token_column(tmp_path):
    db = sqlite3.connect(tmp_path / "legacy.db", isolation_level=None)
    db.execute(
        "CREATE TABLE audit_outbox (event_id TEXT PRIMARY KEY, payload TEXT NOT NULL, "
        "created_at TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0, lease_until TEXT, "
        "delivered_at TEXT, last_error TEXT)"
    )
    SqliteAuditOutbox(db)
    columns = {row[1] for row in db.execute("PRAGMA table_info(audit_outbox)")}
    assert "lease_token" in columns
    db.close()


def test_expired_lease_cannot_acknowledge_or_release_before_reclaim(tmp_path):
    db = sqlite3.connect(tmp_path / "expiry-fence.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    now = datetime(2026, 12, 26, 5, tzinfo=UTC)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "fill"}, event_id="evt-expiry", created_at=now)
    db.execute("COMMIT")
    claimed = queue.claim(now=now, lease=timedelta(seconds=5))[0]
    expired_at = now + timedelta(seconds=6)
    with pytest.raises(AuditOutboxError, match="expired"):
        queue.acknowledge(
            "evt-expiry", lease_token=claimed["lease_token"], now=expired_at
        )
    with pytest.raises(AuditOutboxError, match="expired"):
        queue.release(
            "evt-expiry", claimed["lease_token"], "late delivery", now=expired_at
        )
    assert queue.pending_count() == 1
    reclaimed = queue.claim(now=expired_at)[0]
    assert reclaimed["lease_token"] != claimed["lease_token"]
    queue.acknowledge(
        "evt-expiry", lease_token=reclaimed["lease_token"],
        now=expired_at + timedelta(seconds=1),
    )
    assert queue.pending_count() == 0
    db.close()


@pytest.mark.parametrize("bad_event", [[], None, "text", 7])
def test_enqueue_rejects_non_object_events(tmp_path, bad_event):
    db = sqlite3.connect(tmp_path / "bad-event.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(AuditOutboxError, match="JSON object"):
        queue.enqueue_in_transaction(bad_event)
    db.execute("ROLLBACK")
    assert queue.pending_count() == 0
    db.close()


@pytest.mark.parametrize("bad_limit", [0, -1, 1001, True, 1.5, "2"])
def test_claim_rejects_invalid_limits(tmp_path, bad_limit):
    db = sqlite3.connect(tmp_path / "bad-limit.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    with pytest.raises(AuditOutboxError, match="limit"):
        queue.claim(limit=bad_limit)
    db.close()


def test_incompatible_outbox_schema_fails_closed(tmp_path):
    db = sqlite3.connect(tmp_path / "corrupt-schema.db", isolation_level=None)
    db.execute("CREATE TABLE audit_outbox (event_id TEXT PRIMARY KEY, lease_token TEXT)")
    with pytest.raises(AuditOutboxError, match="schema is incompatible"):
        SqliteAuditOutbox(db)
    db.close()


def test_release_rejects_non_text_error(tmp_path):
    db = sqlite3.connect(tmp_path / "bad-release.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "x"}, event_id="evt")
    db.execute("COMMIT")
    claimed = queue.claim()[0]
    with pytest.raises(AuditOutboxError, match="error must be text"):
        queue.release("evt", claimed["lease_token"], 42)
    db.close()


def test_snapshot_returns_all_rows_without_claiming_or_mutating_them(tmp_path):
    db = sqlite3.connect(tmp_path / "snapshot.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction(
        {"action": "filled", "entity": "paper-1", "detail": {"units": 2}},
        event_id="evt-snapshot",
    )
    db.execute("COMMIT")

    before = queue.pending_count()
    rows = queue.snapshot()

    assert len(rows) == 1
    assert rows[0]["event_id"] == "evt-snapshot"
    assert rows[0]["event"]["detail"]["units"] == 2
    assert rows[0]["delivered_at"] is None
    assert queue.pending_count() == before
    assert queue.claim(now=datetime(2026, 12, 27, tzinfo=UTC))[0]["event_id"] == "evt-snapshot"
    db.close()


@pytest.mark.parametrize("reader", ["claim", "snapshot"])
def test_persisted_duplicate_json_keys_fail_closed(tmp_path, reader):
    db = sqlite3.connect(tmp_path / f"duplicate-payload-{reader}.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute(
        "INSERT INTO audit_outbox(event_id,payload,created_at) VALUES(?,?,?)",
        ("evt-corrupt", '{"action":"fill","action":"cancel"}', datetime.now(UTC).isoformat()),
    )

    with pytest.raises(AuditOutboxError, match="corrupt"):
        getattr(queue, reader)()

    assert queue.pending_count() == 1
    attempts, lease_until, lease_token = db.execute(
        "SELECT attempts,lease_until,lease_token FROM audit_outbox WHERE event_id=?",
        ("evt-corrupt",),
    ).fetchone()
    assert attempts == 0
    assert lease_until is None
    assert lease_token is None
    db.close()


def test_claim_rolls_back_when_interrupted_during_lease_update(tmp_path):
    db = sqlite3.connect(tmp_path / "claim-interruption.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction({"action": "fill"}, event_id="evt-interrupt")
    db.execute("COMMIT")

    class InterruptingConnection:
        def __init__(self, connection):
            self.connection = connection

        @property
        def in_transaction(self):
            return self.connection.in_transaction

        def execute(self, sql, parameters=()):
            if sql.startswith("UPDATE audit_outbox SET lease_until"):
                raise KeyboardInterrupt
            return self.connection.execute(sql, parameters)

    queue._db = InterruptingConnection(db)
    with pytest.raises(KeyboardInterrupt):
        queue.claim()

    assert not db.in_transaction
    queue._db = db
    assert queue.pending_count() == 1
    row = queue.snapshot()[0]
    assert row["attempts"] == 0
    assert row["lease_token"] is None
    db.close()


def test_crash_after_idempotent_sink_append_before_ack_recovers_without_duplicate(tmp_path):
    db = sqlite3.connect(tmp_path / "crash-window.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    sink = AuditLog(tmp_path / "sink.jsonl")
    now = datetime(2026, 12, 31, 10, tzinfo=UTC)

    db.execute("BEGIN IMMEDIATE")
    queue.enqueue_in_transaction(
        {"action": "filled", "entity": "paper-1", "detail": {"units": 2}},
        event_id="evt-crash-window",
        created_at=now,
    )
    db.execute("COMMIT")

    first = queue.claim(now=now, lease=timedelta(seconds=5))[0]
    assert sink.record_once(
        first["event_id"],
        first["event"]["action"],
        first["event"]["entity"],
        **first["event"].get("detail", {}),
    )

    # Simulate process death after the sink fsync but before SQLite acknowledgement.
    reclaimed = queue.claim(now=now + timedelta(seconds=6))[0]
    assert reclaimed["event_id"] == first["event_id"]
    assert reclaimed["attempts"] == 2
    assert not sink.record_once(
        reclaimed["event_id"],
        reclaimed["event"]["action"],
        reclaimed["event"]["entity"],
        **reclaimed["event"].get("detail", {}),
    )
    assert len(sink.entries) == 1
    assert sink.verify()

    queue.acknowledge(
        reclaimed["event_id"],
        lease_token=reclaimed["lease_token"],
        now=now + timedelta(seconds=7),
    )
    assert queue.pending_count() == 0
    db.close()

    reopened_sink = AuditLog(tmp_path / "sink.jsonl")
    assert len(reopened_sink.entries) == 1
    assert reopened_sink.entries[0]["event_id"] == "evt-crash-window"
    assert reopened_sink.verify()


@pytest.mark.parametrize("reader", ["claim", "snapshot"])
def test_persisted_excessive_json_nesting_fails_closed_without_mutating_row(tmp_path, reader):
    db = sqlite3.connect(tmp_path / f"deep-payload-{reader}.db", isolation_level=None)
    queue = SqliteAuditOutbox(db)
    payload = "[" * 1500 + "0" + "]" * 1500
    db.execute(
        "INSERT INTO audit_outbox(event_id,payload,created_at) VALUES(?,?,?)",
        ("evt-deep", payload, datetime.now(UTC).isoformat()),
    )

    with pytest.raises(AuditOutboxError, match="corrupt"):
        getattr(queue, reader)()

    assert queue.pending_count() == 1
    attempts, lease_until, lease_token = db.execute(
        "SELECT attempts,lease_until,lease_token FROM audit_outbox WHERE event_id=?",
        ("evt-deep",),
    ).fetchone()
    assert attempts == 0
    assert lease_until is None
    assert lease_token is None
    assert not db.in_transaction
    db.close()
