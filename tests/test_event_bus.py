from datetime import timedelta
from threading import Event, Thread

import pytest

from akhand_arth.contracts import utc_now
from akhand_arth.event_bus import EventEnvelope, InMemoryEventBus


def make_event(event_id="evt-1", **overrides):
    now = utc_now()
    values = {
        "event_id": event_id,
        "event_type": "market.feature.ready",
        "schema_version": 1,
        "correlation_id": "task-1",
        "source_department": "Data Engineering",
        "created_at": now,
        "expires_at": now + timedelta(minutes=1),
        "payload": {"instrument": "NIFTY", "close": 25000.0},
    }
    values.update(overrides)
    return EventEnvelope(**values)


def test_event_bus_delivers_to_matching_subscribers_only():
    bus = InMemoryEventBus()
    received = []
    bus.subscribe("market.feature.ready", "strategy", received.append)
    bus.subscribe("market.other", "other", received.append)

    result = bus.publish(make_event())

    assert result.delivered_to == ("strategy",)
    assert result.failures == ()
    assert len(received) == 1
    assert received[0].event_id == "evt-1"


def test_event_bus_is_idempotent_and_rejects_event_id_reuse():
    bus = InMemoryEventBus()
    received = []
    bus.subscribe("market.feature.ready", "strategy", received.append)
    event = make_event()

    first = bus.publish(event)
    second = bus.publish(event)

    assert first.duplicate is False
    assert second.duplicate is True
    assert len(received) == 1
    changed = make_event(payload={"instrument": "BANKNIFTY"})
    with pytest.raises(ValueError, match="reused with different content"):
        bus.publish(changed)


def test_event_bus_isolates_subscriber_failure():
    bus = InMemoryEventBus()
    received = []

    def failing_subscriber(_):
        raise RuntimeError("down")

    bus.subscribe("market.feature.ready", "bad", failing_subscriber)
    bus.subscribe("market.feature.ready", "good", received.append)

    result = bus.publish(make_event())

    assert result.delivered_to == ("good",)
    assert result.failures[0].subscriber == "bad"
    assert "RuntimeError" in result.failures[0].error
    assert len(received) == 1


def test_event_bus_retries_failed_subscriber_without_redelivering_successes():
    bus = InMemoryEventBus()
    attempts = {"flaky": 0}
    delivered = []

    def flaky(_):
        attempts["flaky"] += 1
        if attempts["flaky"] == 1:
            raise RuntimeError("temporary outage")

    bus.subscribe("market.feature.ready", "flaky", flaky)
    bus.subscribe("market.feature.ready", "stable", delivered.append)

    event = make_event()
    first = bus.publish(event)
    second = bus.publish(event)

    assert first.duplicate is False
    assert first.failures[0].subscriber == "flaky"
    assert first.delivered_to == ("stable",)
    assert second.duplicate is True
    assert second.delivered_to == ("flaky",)
    assert second.failures == ()
    assert attempts["flaky"] == 2
    assert len(delivered) == 1


def test_event_bus_rejects_expired_and_invalid_lifetime_events():
    bus = InMemoryEventBus()
    now = utc_now()
    with pytest.raises(ValueError, match="expiry must be later"):
        make_event(created_at=now, expires_at=now)
    expired = make_event(
        created_at=now - timedelta(minutes=2),
        expires_at=now - timedelta(seconds=1),
    )
    with pytest.raises(ValueError, match="expired event"):
        bus.publish(expired)


def test_event_bus_bounds_idempotency_window():
    bus = InMemoryEventBus(max_events=2)
    for event_id in ("a", "b", "c"):
        bus.publish(make_event(event_id))
    assert bus.retained_event_ids() == ("b", "c")
    # Once evicted from the bounded window, the old ID may be seen again.
    assert bus.publish(make_event("a")).duplicate is False


def test_event_bus_rejects_duplicate_subscriber():
    bus = InMemoryEventBus()
    bus.subscribe("x", "same", lambda _: None)
    with pytest.raises(ValueError, match="duplicate subscriber"):
        bus.subscribe("x", "same", lambda _: None)


def test_event_bus_does_not_evict_an_inflight_delivery():
    bus = InMemoryEventBus(max_events=1)
    entered = Event()
    release = Event()
    received = []

    def blocking_subscriber(event):
        entered.set()
        if event.event_id == "first":
            assert release.wait(timeout=3)
        received.append(event.event_id)

    bus.subscribe("market.feature.ready", "worker", blocking_subscriber)
    errors = []

    def publish_first():
        try:
            bus.publish(make_event("first"))
        except Exception as exc:  # pragma: no cover - asserted below
            errors.append(exc)

    worker = Thread(target=publish_first)
    worker.start()
    assert entered.wait(timeout=3)

    with pytest.raises(RuntimeError, match="capacity exhausted by unfinished"):
        bus.publish(make_event("second"))

    assert bus.retained_event_ids() == ("first",)
    release.set()
    worker.join(timeout=3)

    assert not worker.is_alive()
    assert errors == []
    assert received == ["first"]

    # Capacity becomes reusable after the original delivery completes.
    result = bus.publish(make_event("second"))
    assert result.delivered_to == ("worker",)
    assert bus.retained_event_ids() == ("second",)


def test_event_bus_retains_failed_delivery_until_retry_succeeds():
    bus = InMemoryEventBus(max_events=1)
    attempts = {"worker": 0}

    def flaky(_):
        attempts["worker"] += 1
        if attempts["worker"] == 1:
            raise RuntimeError("temporary failure")

    bus.subscribe("market.feature.ready", "worker", flaky)
    event = make_event("retryable")

    first = bus.publish(event)
    assert first.failures[0].subscriber == "worker"

    with pytest.raises(RuntimeError, match="capacity exhausted by unfinished"):
        bus.publish(make_event("next"))

    retry = bus.publish(event)
    assert retry.duplicate is True
    assert retry.delivered_to == ("worker",)
    assert retry.failures == ()

    next_result = bus.publish(make_event("next"))
    assert next_result.delivered_to == ("worker",)
    assert attempts["worker"] == 3


def test_late_subscriber_does_not_block_retention_or_receive_old_event():
    bus = InMemoryEventBus(max_events=1)
    first = make_event("before-subscription")

    initial = bus.publish(first)
    assert initial.delivered_to == ()

    received = []
    bus.subscribe("market.feature.ready", "late-worker", received.append)

    retry = bus.publish(first)
    assert retry.duplicate is True
    assert retry.delivered_to == ()
    assert received == []

    next_result = bus.publish(make_event("after-subscription"))
    assert next_result.delivered_to == ("late-worker",)
    assert [event.event_id for event in received] == ["after-subscription"]
    assert bus.retained_event_ids() == ("after-subscription",)
