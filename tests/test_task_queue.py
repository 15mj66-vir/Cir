from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.task_queue import (
    InMemoryTaskQueue,
    LeaseError,
    QueueCapacityError,
    TaskStatus,
)


class Clock:
    def __init__(self):
        self.now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += timedelta(seconds=seconds)


def make_queue(*, max_tasks=10, max_attempts=3):
    clock = Clock()
    counter = iter(f"lease-{i}" for i in range(100))
    queue = InMemoryTaskQueue(
        max_tasks=max_tasks,
        max_attempts=max_attempts,
        clock=clock,
        token_factory=lambda: next(counter),
    )
    return queue, clock


def test_enqueue_is_idempotent_and_rejects_changed_payload():
    queue, clock = make_queue()
    expiry = clock.now + timedelta(minutes=2)
    assert queue.enqueue("task-1", {"instrument": "NIFTY"}, expiry) is True
    assert queue.enqueue("task-1", {"instrument": "NIFTY"}, expiry) is False
    with pytest.raises(ValueError, match="different payload"):
        queue.enqueue("task-1", {"instrument": "BANKNIFTY"}, expiry)


def test_claim_acknowledges_only_with_exact_worker_lease():
    queue, clock = make_queue()
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(minutes=2))
    lease = queue.claim("worker-a", lease_seconds=20)
    assert lease is not None
    with pytest.raises(LeaseError):
        queue.acknowledge(type(lease)(**{**lease.__dict__, "worker_id": "worker-b"}))
    queue.acknowledge(lease)
    assert queue.get("task-1").status is TaskStatus.SUCCEEDED
    assert queue.claim("worker-a") is None


def test_expired_lease_is_requeued_and_stale_ack_is_rejected():
    queue, clock = make_queue()
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(minutes=2))
    first = queue.claim("worker-a", lease_seconds=10)
    clock.advance(11)
    second = queue.claim("worker-b", lease_seconds=10)
    assert second is not None
    assert second.attempt == 2
    with pytest.raises(LeaseError):
        queue.acknowledge(first)
    queue.acknowledge(second)
    assert queue.get("task-1").status is TaskStatus.SUCCEEDED


def test_retry_limit_moves_expired_lease_to_failed():
    queue, clock = make_queue(max_attempts=2)
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(minutes=5))
    queue.claim("worker-a", lease_seconds=5)
    clock.advance(6)
    second = queue.claim("worker-b", lease_seconds=5)
    assert second is not None and second.attempt == 2
    clock.advance(6)
    assert queue.claim("worker-c") is None
    assert queue.get("task-1").status is TaskStatus.FAILED


def test_reject_retries_only_until_attempt_limit():
    queue, clock = make_queue(max_attempts=2)
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(minutes=5))
    first = queue.claim("worker-a")
    queue.reject(first, "temporary", retryable=True)
    second = queue.claim("worker-b")
    queue.reject(second, "still failing", retryable=True)
    assert queue.claim("worker-c") is None
    snapshot = queue.get("task-1")
    assert snapshot.status is TaskStatus.FAILED
    assert snapshot.last_error == "still failing"


def test_task_deadline_expires_queued_and_leased_tasks():
    queue, clock = make_queue()
    queue.enqueue("queued", {"x": 1}, clock.now + timedelta(seconds=5))
    queue.enqueue("leased", {"x": 2}, clock.now + timedelta(seconds=5))
    lease = queue.claim("worker-a")
    assert lease.task_id == "queued"
    clock.advance(6)
    assert queue.claim("worker-b") is None
    assert queue.get("queued").status is TaskStatus.EXPIRED
    assert queue.get("leased").status is TaskStatus.EXPIRED


def test_heartbeat_extends_lease_but_never_past_task_deadline():
    queue, clock = make_queue()
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(seconds=20))
    lease = queue.claim("worker-a", lease_seconds=5)
    clock.advance(3)
    extended = queue.heartbeat(lease, lease_seconds=30)
    assert extended == clock.now + timedelta(seconds=17)
    clock.advance(18)
    with pytest.raises(LeaseError):
        queue.acknowledge(lease)


def test_capacity_evicts_only_terminal_tasks():
    queue, clock = make_queue(max_tasks=1)
    expiry = clock.now + timedelta(minutes=2)
    queue.enqueue("task-1", {"x": 1}, expiry)
    with pytest.raises(QueueCapacityError):
        queue.enqueue("task-2", {"x": 2}, expiry)
    lease = queue.claim("worker-a")
    queue.acknowledge(lease)
    assert queue.enqueue("task-2", {"x": 2}, expiry) is True
    assert queue.get("task-1") is None


def test_payload_must_be_finite_json_and_expiry_timezone_aware():
    queue, clock = make_queue()
    with pytest.raises(ValueError, match="finite JSON"):
        queue.enqueue("bad", {"value": float("nan")}, clock.now + timedelta(minutes=1))
    with pytest.raises(ValueError, match="timezone-aware"):
        queue.enqueue("naive", {"x": 1}, datetime(2026, 12, 20, 12, 1))
    with pytest.raises(ValueError, match="future"):
        queue.enqueue("expired", {"x": 1}, clock.now)


def test_counts_reflect_queue_state():
    queue, clock = make_queue()
    queue.enqueue("task-1", {"x": 1}, clock.now + timedelta(minutes=2))
    queue.enqueue("task-2", {"x": 2}, clock.now + timedelta(minutes=2))
    queue.claim("worker-a")
    counts = queue.counts()
    assert counts == {
        "queued": 1, "leased": 1, "succeeded": 0, "failed": 0, "expired": 0
    }
