import sqlite3
from contextlib import closing
import time
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue
from akhand_arth.task_queue import LeaseError, QueueCapacityError, TaskStatus


def envelope(task_id="task-1", **changes):
    now = datetime.now(UTC)
    values = {
        "task_id": task_id,
        "department_id": "market-intelligence",
        "correlation_id": "corr-001",
        "created_at": now,
        "expires_at": now + timedelta(minutes=5),
        "source_refs": ["feed:nse:seq:10"],
        "payload": {"instrument": "NIFTY", "timeframe": "5m"},
    }
    values.update(changes)
    return DepartmentTaskEnvelope(**values)


def test_queue_persists_task_across_instances_and_process_style_reopen(tmp_path):
    path = tmp_path / "tasks.sqlite"
    first = SQLiteTaskQueue(path)
    task = envelope()
    assert first.enqueue(task) is True
    second = SQLiteTaskQueue(path)
    assert second.enqueue(task) is False
    lease = second.claim("worker-1")
    assert lease is not None
    third = SQLiteTaskQueue(path)
    snapshot = third.get("task-1")
    assert snapshot.status is TaskStatus.LEASED
    assert snapshot.worker_id == "worker-1"
    third.acknowledge(lease)
    assert first.get("task-1").status is TaskStatus.SUCCEEDED


def test_same_id_with_changed_envelope_is_rejected(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    task = envelope()
    queue.enqueue(task)
    with pytest.raises(ValueError, match="different envelope"):
        queue.enqueue(envelope(payload={"instrument": "BANKNIFTY"}))


def test_two_queue_instances_cannot_claim_the_same_task(tmp_path):
    path = tmp_path / "tasks.sqlite"
    first = SQLiteTaskQueue(path)
    second = SQLiteTaskQueue(path)
    first.enqueue(envelope())
    a = first.claim("worker-a")
    b = second.claim("worker-b")
    assert a is not None
    assert b is None


def test_worker_lease_is_fenced_and_reject_can_retry(tmp_path):
    path = tmp_path / "tasks.sqlite"
    queue = SQLiteTaskQueue(path, max_attempts=2)
    queue.enqueue(envelope())
    lease = queue.claim("worker-a")
    assert lease is not None
    with pytest.raises(LeaseError):
        queue.acknowledge(type(lease)(**{**lease.__dict__, "worker_id": "worker-b"}))
    queue.reject(lease, "temporary", retryable=True)
    retry = queue.claim("worker-b")
    assert retry is not None and retry.attempt == 2
    queue.reject(retry, "final", retryable=True)
    assert queue.get("task-1").status is TaskStatus.FAILED


def test_non_retryable_rejection_is_terminal(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    queue.enqueue(envelope())
    lease = queue.claim("worker-a")
    queue.reject(lease, "invalid task", retryable=False)
    assert queue.get("task-1").status is TaskStatus.FAILED


def test_bounded_queue_evicts_only_terminal_records(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite", max_tasks=1)
    queue.enqueue(envelope("first"))
    with pytest.raises(QueueCapacityError):
        queue.enqueue(envelope("second"))
    lease = queue.claim("worker-a")
    queue.acknowledge(lease)
    assert queue.enqueue(envelope("second")) is True
    assert queue.get("first") is None


def test_task_expiry_is_applied_when_reading_status(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    now = datetime.now(UTC)
    task = envelope(created_at=now, expires_at=now + timedelta(milliseconds=150))
    queue.enqueue(task)
    time.sleep(0.2)
    assert queue.get(task.task_id).status is TaskStatus.EXPIRED


def test_counts_cover_empty_and_populated_states(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    assert queue.counts() == {
        "queued": 0, "leased": 0, "succeeded": 0, "failed": 0, "expired": 0
    }
    queue.enqueue(envelope())
    assert queue.counts()["queued"] == 1


def test_worker_claim_is_limited_to_its_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    queue.enqueue(envelope("market-task", department_id="market-intelligence"))
    queue.enqueue(envelope("quant-task", department_id="quant-research"))
    lease = queue.claim("market-worker", department_id="market-intelligence")
    assert lease is not None
    assert lease.task_id == "market-task"
    assert queue.claim("market-worker", department_id="market-intelligence") is None
    quant_lease = queue.claim("quant-worker", department_id="quant-research")
    assert quant_lease is not None
    assert quant_lease.task_id == "quant-task"


def test_worker_status_read_is_limited_to_its_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    queue.enqueue(envelope("market-task", department_id="market-intelligence"))
    assert queue.get("market-task", department_id="quant-research") is None
    assert queue.get("market-task", department_id="market-intelligence") is not None


def test_invalid_department_scope_is_rejected_on_claim(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "tasks.sqlite")
    with pytest.raises(ValueError, match="department_id"):
        queue.claim("worker-1", department_id="")



def test_audit_trail_records_lifecycle_without_payloads_or_secrets(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "audit.sqlite")
    queue.enqueue(envelope())
    lease = queue.claim("audit-worker")
    assert lease is not None
    queue.heartbeat(lease)
    queue.acknowledge(lease)

    events = queue.audit_events(task_id="task-1")
    assert [event["event_type"] for event in reversed(events)] == [
        "task_enqueued",
        "lease_claimed",
        "lease_heartbeat",
        "task_acknowledged",
    ]
    assert all("payload" not in event and "lease_token" not in event for event in events)
    assert all("instrument" not in str(event) for event in events)
    assert queue.audit_events(department_id="quant-research") == []
    with pytest.raises(ValueError, match="limit"):
        queue.audit_events(limit=0)


def test_audit_trail_survives_queue_reopen_and_tracks_retry(tmp_path):
    path = tmp_path / "audit-retry.sqlite"
    queue = SQLiteTaskQueue(path, max_attempts=2)
    queue.enqueue(envelope())
    lease = queue.claim("worker-a")
    assert lease is not None
    queue.reject(lease, "private diagnostic text", retryable=True)

    reopened = SQLiteTaskQueue(path, max_attempts=2)
    events = list(reversed(reopened.audit_events(task_id="task-1")))
    assert [event["event_type"] for event in events] == [
        "task_enqueued",
        "lease_claimed",
        "task_requeued",
    ]
    assert all("private diagnostic text" not in str(event) for event in events)



def test_expired_lease_is_audited_and_requeued_after_queue_reopen(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    path = tmp_path / "lease-recovery.sqlite"
    queue = SQLiteTaskQueue(path, max_attempts=3, clock=lambda: clock_value[0])
    queue.enqueue(envelope(created_at=now, expires_at=now + timedelta(minutes=5)))
    lease = queue.claim("crashed-worker", lease_seconds=1)
    assert lease is not None

    clock_value[0] = now + timedelta(seconds=2)
    reopened = SQLiteTaskQueue(path, max_attempts=3, clock=lambda: clock_value[0])
    snapshot = reopened.get("task-1")
    assert snapshot.status is TaskStatus.QUEUED
    events = list(reversed(reopened.audit_events(task_id="task-1")))
    assert [event["event_type"] for event in events] == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
    ]


def test_task_deadline_expiry_is_audited(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    queue = SQLiteTaskQueue(
        tmp_path / "task-expiry-audit.sqlite",
        clock=lambda: clock_value[0],
    )
    queue.enqueue(envelope(created_at=now, expires_at=now + timedelta(seconds=1)))
    clock_value[0] = now + timedelta(seconds=2)

    assert queue.get("task-1").status is TaskStatus.EXPIRED
    events = queue.audit_events(task_id="task-1")
    assert events[0]["event_type"] == "task_expired"



def test_dead_letters_are_terminal_bounded_and_department_scoped(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "dead-letters.sqlite", max_attempts=2)
    queue.enqueue(envelope("failed-market", department_id="market-intelligence"))
    first = queue.claim("worker-a", department_id="market-intelligence")
    assert first is not None
    queue.reject(first, "private diagnostic", retryable=True)
    second = queue.claim("worker-b", department_id="market-intelligence")
    assert second is not None and second.attempt == 2
    queue.reject(second, "another private diagnostic", retryable=True)

    records = queue.dead_letters(department_id="market-intelligence")
    assert len(records) == 1
    assert records[0].task_id == "failed-market"
    assert records[0].status is TaskStatus.FAILED
    assert records[0].attempts == 2
    assert queue.dead_letters(department_id="quant-research") == []
    assert queue.audit_events(task_id="failed-market")[0]["event_type"] == "task_dead_lettered"
    with pytest.raises(ValueError, match="limit"):
        queue.dead_letters(limit=0)



def test_crashed_worker_exhaustion_moves_task_to_dead_letter_after_restart(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    path = tmp_path / "crash-dead-letter.sqlite"
    first_process = SQLiteTaskQueue(
        path,
        max_attempts=1,
        clock=lambda: clock_value[0],
    )
    first_process.enqueue(
        envelope(created_at=now, expires_at=now + timedelta(minutes=5))
    )
    lease = first_process.claim("worker-that-crashed", lease_seconds=1)
    assert lease is not None

    clock_value[0] = now + timedelta(seconds=2)
    restarted_process = SQLiteTaskQueue(
        path,
        max_attempts=1,
        clock=lambda: clock_value[0],
    )
    dead_letters = restarted_process.dead_letters()
    assert len(dead_letters) == 1
    assert dead_letters[0].task_id == "task-1"
    assert dead_letters[0].status is TaskStatus.FAILED
    assert dead_letters[0].attempts == 1
    event_types = [
        event["event_type"]
        for event in reversed(restarted_process.audit_events(task_id="task-1"))
    ]
    assert event_types == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
        "task_dead_lettered",
    ]



def test_concurrent_duplicate_enqueue_and_claim_are_idempotent(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "concurrent-idempotency.sqlite"
    queues = [SQLiteTaskQueue(path) for _ in range(8)]
    task = envelope("concurrent-task")
    start = Barrier(len(queues))

    def enqueue(queue):
        start.wait()
        return queue.enqueue(task)

    with ThreadPoolExecutor(max_workers=len(queues)) as pool:
        results = list(pool.map(enqueue, queues))
    assert sum(results) == 1

    claim_start = Barrier(len(queues))

    def claim(index):
        claim_start.wait()
        return queues[index].claim(f"worker-{index}")

    with ThreadPoolExecutor(max_workers=len(queues)) as pool:
        leases = list(pool.map(claim, range(len(queues))))
    winners = [lease for lease in leases if lease is not None]
    assert len(winners) == 1
    assert winners[0].task_id == "concurrent-task"
    assert queues[0].counts()["leased"] == 1

def test_heartbeat_cannot_extend_past_task_deadline_or_resurrect_lease(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    queue = SQLiteTaskQueue(
        tmp_path / "heartbeat-fencing.sqlite",
        clock=lambda: clock_value[0],
    )
    task = envelope(
        created_at=now,
        expires_at=now + timedelta(seconds=10),
    )
    queue.enqueue(task)
    lease = queue.claim("heartbeat-worker", lease_seconds=4)
    assert lease is not None

    extended_until = queue.heartbeat(lease, lease_seconds=30)
    assert extended_until == task.expires_at

    clock_value[0] = task.expires_at + timedelta(milliseconds=1)
    with pytest.raises(LeaseError, match="invalid, expired"):
        queue.heartbeat(lease, lease_seconds=30)
    assert queue.get(task.task_id).status is TaskStatus.EXPIRED

def test_enqueue_rolls_back_task_when_audit_insert_fails(tmp_path):
    database = tmp_path / "enqueue-audit-rollback.sqlite"
    queue = SQLiteTaskQueue(database)
    task = envelope("audit-rollback-task")
    with closing(queue._connect()) as db:
        db.execute(
            """
            CREATE TRIGGER reject_task_enqueue_audit
            BEFORE INSERT ON department_task_audit
            WHEN NEW.event_type = 'task_enqueued'
            BEGIN
                SELECT RAISE(ABORT, 'simulated audit storage failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated audit storage failure"):
        queue.enqueue(task)
    assert queue.get(task.task_id) is None
    assert queue.audit_events(task_id=task.task_id) == []

    with closing(queue._connect()) as db:
        db.execute("DROP TRIGGER reject_task_enqueue_audit")
    assert queue.enqueue(task) is True
    assert queue.get(task.task_id).status is TaskStatus.QUEUED
    events = queue.audit_events(task_id=task.task_id)
    assert [event["event_type"] for event in events] == ["task_enqueued"]

def test_acknowledgement_rolls_back_when_audit_persistence_fails(tmp_path):
    database = tmp_path / "ack-audit-rollback.sqlite"
    queue = SQLiteTaskQueue(database)
    task = envelope("ack-audit-rollback-task")
    queue.enqueue(task)
    lease = queue.claim("ack-worker")
    assert lease is not None

    with closing(queue._connect()) as db:
        db.execute(
            """
            CREATE TRIGGER reject_task_ack_audit
            BEFORE INSERT ON department_task_audit
            WHEN NEW.event_type = 'task_acknowledged'
            BEGIN
                SELECT RAISE(ABORT, 'simulated acknowledgement audit failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated acknowledgement audit failure"):
        queue.acknowledge(lease)

    snapshot = queue.get(task.task_id)
    assert snapshot.status is TaskStatus.LEASED
    assert snapshot.worker_id == "ack-worker"
    assert [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ] == ["task_enqueued", "lease_claimed"]

    with closing(queue._connect()) as db:
        db.execute("DROP TRIGGER reject_task_ack_audit")
    queue.acknowledge(lease)
    assert queue.get(task.task_id).status is TaskStatus.SUCCEEDED
    assert [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ] == ["task_enqueued", "lease_claimed", "task_acknowledged"]

def test_crashed_worker_cannot_acknowledge_after_lease_recovery_and_reclaim(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    queue = SQLiteTaskQueue(
        tmp_path / "stale-worker-fence.sqlite",
        max_attempts=3,
        clock=lambda: clock_value[0],
    )
    queue.enqueue(
        envelope(
            "stale-worker-task",
            created_at=now,
            expires_at=now + timedelta(minutes=5),
        )
    )
    stale_lease = queue.claim("worker-before-crash", lease_seconds=1)
    assert stale_lease is not None

    clock_value[0] = now + timedelta(seconds=2)
    recovered = queue.claim("worker-after-restart", lease_seconds=30)
    assert recovered is not None
    assert recovered.attempt == 2

    with pytest.raises(LeaseError, match="invalid, expired"):
        queue.acknowledge(stale_lease)
    assert queue.get("stale-worker-task").status is TaskStatus.LEASED
    assert queue.get("stale-worker-task").worker_id == "worker-after-restart"

    queue.acknowledge(recovered)
    assert queue.get("stale-worker-task").status is TaskStatus.SUCCEEDED
    events = [
        event["event_type"]
        for event in reversed(queue.audit_events(task_id="stale-worker-task"))
    ]
    assert events == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
        "lease_claimed",
        "task_acknowledged",
    ]

def test_claim_rolls_back_lease_when_audit_persistence_fails(tmp_path):
    database = tmp_path / "claim-audit-rollback.sqlite"
    queue = SQLiteTaskQueue(database)
    task = envelope("claim-audit-rollback-task")
    queue.enqueue(task)
    with closing(queue._connect()) as db:
        db.execute(
            """
            CREATE TRIGGER reject_lease_claim_audit
            BEFORE INSERT ON department_task_audit
            WHEN NEW.event_type = 'lease_claimed'
            BEGIN
                SELECT RAISE(ABORT, 'simulated claim audit failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated claim audit failure"):
        queue.claim("claim-worker")
    snapshot = queue.get(task.task_id)
    assert snapshot.status is TaskStatus.QUEUED
    assert snapshot.worker_id is None
    assert snapshot.attempts == 0
    assert [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ] == ["task_enqueued"]

    with closing(queue._connect()) as db:
        db.execute("DROP TRIGGER reject_lease_claim_audit")
    lease = queue.claim("claim-worker")
    assert lease is not None
    assert lease.attempt == 1
    assert queue.get(task.task_id).status is TaskStatus.LEASED

def test_many_concurrent_workers_claim_distinct_tasks_exactly_once(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "many-worker-claims.sqlite"
    worker_count = 24
    queues = [SQLiteTaskQueue(path) for _ in range(worker_count)]
    for index in range(worker_count):
        assert queues[index].enqueue(envelope(f"parallel-task-{index:02d}")) is True

    start = Barrier(worker_count)

    def claim(index):
        start.wait()
        return queues[index].claim(f"parallel-worker-{index:02d}")

    with ThreadPoolExecutor(max_workers=worker_count) as pool:
        leases = list(pool.map(claim, range(worker_count)))

    claimed = [lease for lease in leases if lease is not None]
    claimed_ids = [lease.task_id for lease in claimed]
    assert len(claimed) == worker_count
    assert len(set(claimed_ids)) == worker_count
    assert set(claimed_ids) == {f"parallel-task-{index:02d}" for index in range(worker_count)}
    assert queues[0].counts()["leased"] == worker_count
    assert queues[0].counts()["queued"] == 0

def test_capacity_pressure_evicts_oldest_terminal_and_preserves_active_tasks(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "capacity-pressure.sqlite", max_tasks=2)
    terminal = envelope(
        "terminal-oldest",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    active = envelope(
        "active-task",
        created_at=now + timedelta(seconds=1),
        expires_at=now + timedelta(minutes=5),
    )
    replacement = envelope(
        "replacement-task",
        created_at=now + timedelta(seconds=2),
        expires_at=now + timedelta(minutes=5),
    )
    queue.enqueue(terminal)
    terminal_lease = queue.claim("terminal-worker")
    assert terminal_lease is not None
    queue.acknowledge(terminal_lease)
    queue.enqueue(active)

    assert queue.enqueue(replacement) is True
    assert queue.get("terminal-oldest") is None
    assert queue.get("active-task").status is TaskStatus.QUEUED
    assert queue.get("replacement-task").status is TaskStatus.QUEUED
    historical_events = [
        event["event_type"]
        for event in reversed(queue.audit_events(task_id="terminal-oldest"))
    ]
    assert historical_events == ["task_enqueued", "lease_claimed", "task_acknowledged"]


def test_full_active_queue_rejects_enqueue_without_mutating_existing_tasks(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(tmp_path / "active-capacity.sqlite", max_tasks=2)
    for index in range(2):
        queue.enqueue(
            envelope(
                f"active-{index}",
                created_at=now + timedelta(seconds=index),
                expires_at=now + timedelta(minutes=5),
            )
        )
    leases = [queue.claim(f"active-worker-{index}") for index in range(2)]
    assert all(lease is not None for lease in leases)

    with pytest.raises(QueueCapacityError):
        queue.enqueue(
            envelope(
                "must-not-enter",
                created_at=now + timedelta(seconds=3),
                expires_at=now + timedelta(minutes=5),
            )
        )

    assert queue.get("active-0").status is TaskStatus.LEASED
    assert queue.get("active-1").status is TaskStatus.LEASED
    assert queue.get("must-not-enter") is None
    assert queue.counts()["leased"] == 2
    assert queue.audit_events(task_id="must-not-enter") == []

def test_failed_enqueue_rolls_back_terminal_eviction_and_audit(tmp_path):
    database = tmp_path / "capacity-eviction-rollback.sqlite"
    queue = SQLiteTaskQueue(database, max_tasks=1)
    queue.enqueue(envelope("keep-terminal"))
    lease = queue.claim("terminal-worker")
    assert lease is not None
    queue.acknowledge(lease)

    with closing(queue._connect()) as db:
        db.execute(
            """
            CREATE TRIGGER reject_replacement_audit
            BEFORE INSERT ON department_task_audit
            WHEN NEW.event_type = 'task_enqueued'
            AND NEW.task_id = 'replacement-fails'
            BEGIN
                SELECT RAISE(ABORT, 'simulated replacement audit failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated replacement audit failure"):
        queue.enqueue(envelope("replacement-fails"))

    assert queue.get("keep-terminal").status is TaskStatus.SUCCEEDED
    assert queue.get("replacement-fails") is None
    assert [
        event["event_type"] for event in reversed(queue.audit_events(task_id="keep-terminal"))
    ] == ["task_enqueued", "lease_claimed", "task_acknowledged"]
    assert queue.audit_events(task_id="replacement-fails") == []

    with closing(queue._connect()) as db:
        db.execute("DROP TRIGGER reject_replacement_audit")
    assert queue.enqueue(envelope("replacement-fails")) is True
    assert queue.get("keep-terminal") is None
    assert queue.get("replacement-fails").status is TaskStatus.QUEUED

def test_lease_expiry_sweep_rolls_back_when_audit_write_fails(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    database = tmp_path / "lease-sweep-rollback.sqlite"
    queue = SQLiteTaskQueue(
        database,
        max_attempts=3,
        clock=lambda: clock_value[0],
    )
    task = envelope(
        "sweep-rollback-task",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    queue.enqueue(task)
    first_lease = queue.claim("worker-before-expiry", lease_seconds=1)
    assert first_lease is not None

    clock_value[0] = now + timedelta(seconds=2)
    with closing(queue._connect()) as db:
        db.execute(
            """
            CREATE TRIGGER reject_lease_expiry_audit
            BEFORE INSERT ON department_task_audit
            WHEN NEW.event_type = 'lease_expired'
            BEGIN
                SELECT RAISE(ABORT, 'simulated lease expiry audit failure');
            END
            """
        )

    with pytest.raises(sqlite3.IntegrityError, match="simulated lease expiry audit failure"):
        queue.claim("worker-after-restart")
    with closing(queue._connect()) as db:
        snapshot = db.execute(
            "SELECT status, worker_id, attempts FROM department_tasks WHERE task_id = ?",
            (task.task_id,),
        ).fetchone()
    assert snapshot["status"] == TaskStatus.LEASED.value
    assert snapshot["worker_id"] == "worker-before-expiry"
    assert snapshot["attempts"] == 1
    event_types = [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ]
    assert event_types == ["task_enqueued", "lease_claimed"]

    with closing(queue._connect()) as db:
        db.execute("DROP TRIGGER reject_lease_expiry_audit")
    recovered = queue.claim("worker-after-restart")
    assert recovered is not None
    assert recovered.attempt == 2
    assert queue.get(task.task_id).worker_id == "worker-after-restart"
    event_types = [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ]
    assert event_types == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
        "lease_claimed",
    ]



def test_retry_exhaustion_is_listed_as_department_scoped_dead_letter(tmp_path):
    now = datetime.now(UTC)
    queue = SQLiteTaskQueue(
        tmp_path / "dead-letter-retries.sqlite",
        max_attempts=2,
        clock=lambda: now,
    )
    queue.enqueue(
        envelope(
            "market-dead-letter",
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            department_id="market-intelligence",
        )
    )
    queue.enqueue(
        envelope(
            "quant-dead-letter",
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            department_id="quant-research",
        )
    )

    first = queue.claim("market-worker-1", department_id="market-intelligence")
    assert first is not None
    queue.reject(first, "first transient failure", retryable=True)
    retry = queue.claim("market-worker-2", department_id="market-intelligence")
    assert retry is not None and retry.attempt == 2
    queue.reject(retry, "second transient failure", retryable=True)

    dead_letters = queue.dead_letters(department_id="market-intelligence")
    assert len(dead_letters) == 1
    assert dead_letters[0].task_id == "market-dead-letter"
    assert dead_letters[0].status is TaskStatus.FAILED
    assert dead_letters[0].attempts == 2
    assert queue.dead_letters(department_id="quant-research") == []
    assert queue.get("quant-dead-letter").status is TaskStatus.QUEUED
    assert queue.claim("market-worker-3", department_id="market-intelligence") is None

    event_types = [
        event["event_type"]
        for event in reversed(queue.audit_events(task_id="market-dead-letter"))
    ]
    assert event_types == [
        "task_enqueued",
        "lease_claimed",
        "task_requeued",
        "lease_claimed",
        "task_dead_lettered",
    ]


def test_expired_tasks_are_not_retried_or_exposed_as_dead_letters(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    queue = SQLiteTaskQueue(
        tmp_path / "expired-task-recovery.sqlite",
        max_attempts=3,
        clock=lambda: clock_value[0],
    )
    task = envelope(
        "expires-before-retry",
        created_at=now,
        expires_at=now + timedelta(seconds=2),
    )
    queue.enqueue(task)
    lease = queue.claim("worker-before-deadline", lease_seconds=1)
    assert lease is not None

    # A lease that expires before the task deadline is retryable.
    clock_value[0] = now + timedelta(seconds=1, milliseconds=500)
    reclaimed = queue.claim("worker-after-lease-expiry")
    assert reclaimed is not None and reclaimed.attempt == 2

    # The task deadline is absolute: no further retry may revive it.
    clock_value[0] = now + timedelta(seconds=3)
    assert queue.claim("worker-after-task-deadline") is None
    snapshot = queue.get(task.task_id)
    assert snapshot.status is TaskStatus.EXPIRED
    assert snapshot.attempts == 2
    assert queue.dead_letters() == []
    event_types = [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ]
    assert event_types == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
        "lease_claimed",
        "task_expired",
    ]



def test_repeated_worker_crashes_dead_letter_on_final_lease_expiry(tmp_path):
    now = datetime.now(UTC)
    clock_value = [now]
    queue = SQLiteTaskQueue(
        tmp_path / "crash-dead-letter.sqlite",
        max_attempts=2,
        clock=lambda: clock_value[0],
    )
    task = envelope(
        "crash-dead-letter-task",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
    )
    queue.enqueue(task)

    first = queue.claim("crashed-worker-1", lease_seconds=1)
    assert first is not None and first.attempt == 1
    clock_value[0] = now + timedelta(seconds=2)
    second = queue.claim("recovery-worker-2", lease_seconds=1)
    assert second is not None and second.attempt == 2

    # The second worker crashes too; the final expired lease exhausts attempts.
    clock_value[0] = now + timedelta(seconds=4)
    assert queue.claim("recovery-worker-3") is None
    dead_letters = queue.dead_letters()
    assert len(dead_letters) == 1
    assert dead_letters[0].task_id == task.task_id
    assert dead_letters[0].status is TaskStatus.FAILED
    assert dead_letters[0].attempts == 2
    assert dead_letters[0].worker_id is None
    assert dead_letters[0].lease_until is None

    event_types = [
        event["event_type"] for event in reversed(queue.audit_events(task_id=task.task_id))
    ]
    assert event_types == [
        "task_enqueued",
        "lease_claimed",
        "lease_expired",
        "lease_claimed",
        "lease_expired",
        "task_dead_lettered",
    ]
