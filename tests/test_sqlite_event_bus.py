import sqlite3
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.event_bus import EventEnvelope
from akhand_arth.sqlite_event_bus import SqliteEventBus

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def make_event(*, event_id="event-1", payload=None, expires=60):
    return EventEnvelope(
        event_id=event_id,
        event_type="market.depth.snapshot.v1",
        schema_version=1,
        correlation_id="instrument-1",
        source_department="Data Engineering",
        created_at=NOW,
        expires_at=NOW + timedelta(seconds=expires),
        payload=payload or {"instrument_id": "NSE:RELIANCE", "sequence": 1},
    )


def test_sqlite_bus_persists_event_and_backfills_late_subscriber(tmp_path):
    database = tmp_path / "events.sqlite3"
    first = SqliteEventBus(database, clock=lambda: NOW)
    event = make_event()
    published = first.publish(event)
    assert published.delivered_to == ()
    assert first.pending_count() == 0

    second = SqliteEventBus(database, clock=lambda: NOW)
    received = []
    replayed = second.subscribe(
        event.event_type, "technical-analysis", received.append
    )
    assert replayed[0].event_id == event.event_id
    assert replayed[0].delivered_to == ("technical-analysis",)
    assert received[0].payload["instrument_id"] == "NSE:RELIANCE"
    assert second.pending_count() == 0


def test_publish_is_idempotent_for_same_event_and_rejects_changed_payload(tmp_path):
    bus = SqliteEventBus(tmp_path / "events.sqlite3", clock=lambda: NOW)
    received = []
    bus.subscribe("market.depth.snapshot.v1", "consumer", received.append)
    event = make_event()

    first = bus.publish(event)
    second = bus.publish(event)

    assert first.duplicate is False
    assert second.duplicate is True
    assert len(received) == 1
    changed = event.model_copy(update={"payload": {"instrument_id": "NSE:TCS"}})
    with pytest.raises(ValueError, match="different content"):
        bus.publish(changed)


def test_failed_subscriber_is_retryable_and_error_text_is_sanitized(tmp_path):
    bus = SqliteEventBus(tmp_path / "events.sqlite3", clock=lambda: NOW)
    attempts = {"count": 0}
    received = []

    def flaky(event):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise RuntimeError("secret access token")
        received.append(event)

    bus.subscribe("market.depth.snapshot.v1", "flaky", flaky)
    first = bus.publish(make_event())
    assert first.failures[0].error == "RuntimeError"
    assert "secret" not in first.failures[0].error
    assert bus.pending_count("event-1") == 1

    retried = bus.drain(event_id="event-1")
    assert retried[0].delivered_to == ("flaky",)
    assert retried[0].failures == ()
    assert attempts["count"] == 2
    assert len(received) == 1
    assert bus.pending_count("event-1") == 0


def test_expired_events_are_purged_and_never_delivered(tmp_path):
    now = [NOW]
    bus = SqliteEventBus(tmp_path / "events.sqlite3", clock=lambda: now[0])
    event = make_event(expires=5)
    bus.publish(event)
    now[0] = NOW + timedelta(seconds=6)

    assert bus.purge_expired() == 1
    assert bus.pending_count() == 0
    with pytest.raises(ValueError, match="expired"):
        bus.publish(event)


def test_expired_worker_lease_can_be_reclaimed_after_restart(tmp_path):
    database = tmp_path / "events.sqlite3"
    bus = SqliteEventBus(database, clock=lambda: NOW)
    event = make_event()
    bus.publish(event)

    with sqlite3.connect(database) as connection:
        connection.execute(
            """
            INSERT INTO deliveries(
                event_id, subscriber_id, status, attempts, lease_owner, lease_until
            ) VALUES (?, ?, 'inflight', 1, ?, ?)
            """,
            (
                event.event_id,
                "worker",
                "crashed-worker",
                (NOW - timedelta(seconds=1)).isoformat(),
            ),
        )

    recovered = SqliteEventBus(database, clock=lambda: NOW)
    received = []
    results = recovered.subscribe(event.event_type, "worker", received.append)
    assert results[0].delivered_to == ("worker",)
    assert len(received) == 1


def test_corrupt_persisted_envelope_is_dead_lettered(tmp_path):
    database = tmp_path / "events.sqlite3"
    bus = SqliteEventBus(database, clock=lambda: NOW)
    event = make_event()
    bus.publish(event)
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE events SET event_json=? WHERE event_id=?",
            ("{}", event.event_id),
        )

    recovered = SqliteEventBus(database, clock=lambda: NOW)
    result = recovered.subscribe(event.event_type, "consumer", lambda _: None)
    assert result[0].failures[0].error == "invalid persisted event or fingerprint mismatch"
    with sqlite3.connect(database) as connection:
        status = connection.execute(
            "SELECT status FROM deliveries WHERE event_id=? AND subscriber_id=?",
            (event.event_id, "consumer"),
        ).fetchone()[0]
    assert status == "dead"
    assert recovered.pending_count() == 0



def test_valid_but_tampered_persisted_payload_fails_fingerprint_check(tmp_path):
    database = tmp_path / "events.sqlite3"
    bus = SqliteEventBus(database, clock=lambda: NOW)
    event = make_event()
    bus.publish(event)
    tampered = event.model_copy(update={"payload": {"instrument_id": "NSE:FAKE"}})
    with sqlite3.connect(database) as connection:
        connection.execute(
            "UPDATE events SET event_json=? WHERE event_id=?",
            (tampered.model_dump_json(), event.event_id),
        )

    recovered = SqliteEventBus(database, clock=lambda: NOW)
    result = recovered.subscribe(event.event_type, "consumer", lambda _: None)
    assert result[0].failures[0].error == "invalid persisted event or fingerprint mismatch"


def test_subscriber_ids_are_unique_per_event_type(tmp_path):
    bus = SqliteEventBus(tmp_path / "events.sqlite3", clock=lambda: NOW)
    def callback(_):
        return None

    bus.subscribe("market.depth.snapshot.v1", "consumer", callback)
    with pytest.raises(ValueError, match="duplicate subscriber"):
        bus.subscribe("market.depth.snapshot.v1", "consumer", callback)


@pytest.mark.parametrize("lease", [0, -1, 3601])
def test_invalid_lease_duration_is_rejected(tmp_path, lease):
    with pytest.raises(ValueError, match="lease_seconds"):
        SqliteEventBus(tmp_path / f"events-{lease}.sqlite3", lease_seconds=lease)


def test_memory_database_is_rejected():
    with pytest.raises(ValueError, match="persistent SQLite"):
        SqliteEventBus(":memory:")


def test_drain_requires_positive_delivery_limit(tmp_path):
    bus = SqliteEventBus(tmp_path / "events.sqlite3", clock=lambda: NOW)
    with pytest.raises(ValueError, match="max_deliveries"):
        bus.drain(max_deliveries=0)
