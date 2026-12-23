from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import RoutedTaskEnvelope, TaskStatus
from akhand_arth.department_task_store import SqliteDepartmentTaskStore

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def make_envelope(**changes):
    body = {
        "department_id": "market-intelligence",
        "task_id": "task-001",
        "correlation_id": "corr-001",
        "schema_version": "1.0",
        "created_at": NOW,
        "expires_at": NOW + timedelta(minutes=10),
        "status": TaskStatus.QUEUED,
        "payload": {"objective": "Assess NIFTY", "instrument": "NIFTY", "context": {}},
    }
    return RoutedTaskEnvelope(**(body | changes))


def make_store(tmp_path):
    return SqliteDepartmentTaskStore(tmp_path / "tasks.db")


def test_enqueue_is_idempotent_for_identical_task(tmp_path):
    store = make_store(tmp_path)
    item = make_envelope()
    assert store.enqueue(item) is True
    assert store.enqueue(item) is False
    assert store.get(item.task_id)["status"] == "queued"
    store.close()


def test_enqueue_rejects_same_id_with_different_content(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    with pytest.raises(ValueError, match="different envelope"):
        store.enqueue(make_envelope(payload={"objective": "different"}))
    store.close()


def test_enqueue_rejects_non_queued_envelope(tmp_path):
    store = make_store(tmp_path)
    with pytest.raises(ValueError, match="only queued"):
        store.enqueue(make_envelope(status=TaskStatus.RUNNING))
    store.close()


def test_claim_marks_running_and_increments_attempts(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    claimed = store.claim_next(now=NOW)
    assert claimed.envelope.status is TaskStatus.RUNNING
    assert claimed.lease_token == 1
    assert store.get("task-001")["attempts"] == 1
    store.close()


def test_claim_returns_none_when_queue_is_empty(tmp_path):
    store = make_store(tmp_path)
    assert store.claim_next(now=NOW) is None
    store.close()


def test_claim_expires_stale_tasks_without_dispatching(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope(created_at=NOW - timedelta(seconds=1), expires_at=NOW))
    assert store.claim_next(now=NOW) is None
    assert store.get("task-001")["status"] == "expired"
    store.close()


def test_expired_running_lease_is_reclaimed(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    first = store.claim_next(now=NOW, lease_seconds=10)
    second = store.claim_next(now=NOW + timedelta(seconds=11), lease_seconds=10)
    assert first.envelope.status is TaskStatus.RUNNING
    assert second.envelope.status is TaskStatus.RUNNING
    assert second.lease_token == first.lease_token + 1
    assert store.get("task-001")["attempts"] == 2
    store.close()


def test_complete_persists_result_and_prevents_second_completion(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW)
    store.complete("task-001", {"finding_count": 2}, lease_token=lease.lease_token, now=NOW)
    assert store.get("task-001")["status"] == "completed"
    assert store.get("task-001")["result"] == {"finding_count": 2}
    with pytest.raises(ValueError, match="not currently leased"):
        store.complete("task-001", {}, lease_token=lease.lease_token, now=NOW)
    store.close()


def test_fail_retries_then_stops_at_attempt_limit(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    first = store.claim_next(now=NOW)
    assert (
        store.fail("task-001", "temporary", max_attempts=2, lease_token=first.lease_token, now=NOW)
        is TaskStatus.QUEUED
    )
    second = store.claim_next(now=NOW + timedelta(seconds=1))
    assert (
        store.fail(
            "task-001",
            "again",
            max_attempts=2,
            lease_token=second.lease_token,
            now=NOW + timedelta(seconds=1),
        )
        is TaskStatus.FAILED
    )
    assert store.get("task-001")["status"] == "failed"
    store.close()


def test_result_rejects_non_finite_json(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW)
    with pytest.raises(ValueError):
        store.complete("task-001", {"bad": float("nan")}, lease_token=lease.lease_token, now=NOW)
    store.close()


def test_lease_duration_is_bounded(tmp_path):
    store = make_store(tmp_path)
    with pytest.raises(ValueError, match="lease_seconds"):
        store.claim_next(now=NOW, lease_seconds=0)
    store.close()


def test_expired_lease_cannot_write_even_before_reclaim(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW, lease_seconds=5)
    expired_at = NOW + timedelta(seconds=6)
    with pytest.raises(ValueError, match="not currently leased"):
        store.complete("task-001", {"late": True}, lease_token=lease.lease_token, now=expired_at)
    with pytest.raises(ValueError, match="lease expired"):
        store.fail("task-001", "late failure", lease_token=lease.lease_token, now=expired_at)
    assert store.get("task-001")["status"] == "running"
    store.close()


def test_stale_worker_cannot_complete_after_lease_is_reclaimed(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    first = store.claim_next(now=NOW, lease_seconds=5)
    second = store.claim_next(now=NOW + timedelta(seconds=6), lease_seconds=5)
    with pytest.raises(ValueError, match="not currently leased"):
        store.complete(
            "task-001",
            {"stale": True},
            lease_token=first.lease_token,
            now=NOW + timedelta(seconds=6),
        )
    store.complete(
        "task-001",
        {"current": True},
        lease_token=second.lease_token,
        now=NOW + timedelta(seconds=6),
    )
    assert store.get("task-001")["result"] == {"current": True}
    store.close()


def test_stale_worker_cannot_fail_reclaimed_task(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    first = store.claim_next(now=NOW, lease_seconds=5)
    second = store.claim_next(now=NOW + timedelta(seconds=6), lease_seconds=5)
    with pytest.raises(ValueError, match="stale"):
        store.fail(
            "task-001",
            "late failure",
            lease_token=first.lease_token,
            now=NOW + timedelta(seconds=6),
        )
    assert store.get("task-001")["status"] == "running"
    assert (
        store.fail(
            "task-001",
            "current failure",
            lease_token=second.lease_token,
            max_attempts=2,
            now=NOW + timedelta(seconds=6),
        )
        is TaskStatus.FAILED
    )
    assert store.get("task-001")["status"] == "failed"
    store.close()


def test_lease_is_capped_at_task_expiry(tmp_path):
    store = make_store(tmp_path)
    expiry = NOW + timedelta(seconds=4)
    store.enqueue(make_envelope(expires_at=expiry))
    lease = store.claim_next(now=NOW, lease_seconds=60)
    assert lease is not None
    assert store.get("task-001")["lease_until"] == expiry.isoformat()
    store.close()


def test_renew_lease_extends_deadline_without_changing_fencing_token(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW, lease_seconds=5)
    renewed = store.renew_lease(
        "task-001",
        lease_token=lease.lease_token,
        lease_seconds=10,
        now=NOW + timedelta(seconds=2),
    )
    assert renewed == NOW + timedelta(seconds=12)
    saved = store.get("task-001")
    assert saved["lease_until"] == renewed.isoformat()
    assert saved["attempts"] == lease.lease_token
    store.complete(
        "task-001",
        {"renewed": True},
        lease_token=lease.lease_token,
        now=NOW + timedelta(seconds=11),
    )
    assert store.get("task-001")["status"] == "completed"
    store.close()


def test_renew_lease_rejects_stale_worker_token(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    first = store.claim_next(now=NOW, lease_seconds=5)
    second = store.claim_next(now=NOW + timedelta(seconds=6), lease_seconds=5)
    with pytest.raises(ValueError, match="stale"):
        store.renew_lease(
            "task-001",
            lease_token=first.lease_token,
            lease_seconds=10,
            now=NOW + timedelta(seconds=6),
        )
    renewed = store.renew_lease(
        "task-001",
        lease_token=second.lease_token,
        lease_seconds=10,
        now=NOW + timedelta(seconds=6),
    )
    assert renewed == NOW + timedelta(seconds=16)
    store.close()


def test_renew_lease_never_exceeds_task_expiry(tmp_path):
    store = make_store(tmp_path)
    expiry = NOW + timedelta(seconds=8)
    store.enqueue(make_envelope(expires_at=expiry))
    lease = store.claim_next(now=NOW, lease_seconds=3)
    renewed = store.renew_lease(
        "task-001",
        lease_token=lease.lease_token,
        lease_seconds=30,
        now=NOW + timedelta(seconds=2),
    )
    assert renewed == expiry
    store.close()


def test_renew_lease_rejects_expired_lease_and_invalid_duration(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW, lease_seconds=2)
    with pytest.raises(ValueError, match="lease_seconds"):
        store.renew_lease("task-001", lease_token=lease.lease_token, lease_seconds=0, now=NOW)
    with pytest.raises(ValueError, match="stale, expired"):
        store.renew_lease(
            "task-001",
            lease_token=lease.lease_token,
            lease_seconds=10,
            now=NOW + timedelta(seconds=3),
        )
    store.close()


def test_claim_next_can_be_scoped_to_operational_department_ids(tmp_path):
    store = SqliteDepartmentTaskStore(tmp_path / "scoped.db")
    try:
        core = make_envelope(task_id="core", department_id="core-research")
        options = make_envelope(task_id="options", department_id="options-intelligence")
        store.enqueue(options)
        store.enqueue(core)
        lease = store.claim_next(now=NOW, department_ids=frozenset({"core-research"}))
        assert lease is not None
        assert lease.envelope.task_id == "core"
        assert store.get("options")["status"] == "queued"
        assert store.claim_next(now=NOW, department_ids=frozenset()) is None
    finally:
        store.close()


def test_worker_heartbeat_is_persisted_and_updated(tmp_path):
    store = make_store(tmp_path)
    departments = frozenset({"core-research"})
    store.record_worker_heartbeat("worker-a", departments, status="running", now=NOW)
    first = store.get_worker_heartbeats()
    assert first == [
        {
            "worker_id": "worker-a",
            "department_ids": ["core-research"],
            "status": "running",
            "last_heartbeat_at": NOW.isoformat(),
            "last_error": None,
        }
    ]

    later = NOW + timedelta(seconds=10)
    store.record_worker_heartbeat(
        "worker-a", departments, status="stopped", now=later, last_error="shutdown"
    )
    updated = store.get_worker_heartbeats()
    assert len(updated) == 1
    assert updated[0]["status"] == "stopped"
    assert updated[0]["last_heartbeat_at"] == later.isoformat()
    assert updated[0]["last_error"] == "shutdown"
    store.close()


@pytest.mark.parametrize(
    "kwargs",
    [
        {"worker_id": ""},
        {"department_ids": frozenset()},
        {"status": "unknown"},
        {"now": datetime(2026, 12, 20, 10, 0)},
    ],
)
def test_worker_heartbeat_rejects_invalid_values(tmp_path, kwargs):
    store = make_store(tmp_path)
    values = {
        "worker_id": "worker-a",
        "department_ids": frozenset({"core-research"}),
        "now": NOW,
    }
    values.update(kwargs)
    with pytest.raises(ValueError):
        store.record_worker_heartbeat(**values)
    store.close()
