from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.department_workers import (
    DepartmentDispatcher,
    DepartmentWorker,
    DepartmentWorkerSupervisor,
)
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue
from akhand_arth.task_queue import TaskStatus


def add_task(queue, task_id, department_id, payload=None):
    now = datetime.now(UTC)
    queue.enqueue(
        DepartmentTaskEnvelope(
            task_id=task_id,
            department_id=department_id,
            correlation_id=f"corr-{task_id}",
            created_at=now,
            expires_at=now + timedelta(minutes=5),
            payload=payload or {"value": task_id},
        )
    )


def test_worker_processes_only_its_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "worker.sqlite")
    add_task(queue, "market-1", "market-intelligence")
    add_task(queue, "quant-1", "quant-research")
    handled = []
    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=lambda task_id, payload: handled.append((task_id, payload)) or {"ok": True},
    )

    result = worker.run_once()

    assert result is not None and result.state == "succeeded"
    assert result.task_id == "market-1"
    assert handled == [("market-1", {"value": "market-1"})]
    assert queue.get("market-1", department_id="market-intelligence").status is TaskStatus.SUCCEEDED
    assert queue.get("quant-1", department_id="quant-research").status is TaskStatus.QUEUED
    assert worker.run_once() is None


def test_worker_heartbeats_long_running_handler_and_prevents_duplicate_claim(tmp_path):
    import time

    queue = SQLiteTaskQueue(tmp_path / "heartbeat.sqlite")
    add_task(queue, "long-task", "market-intelligence")

    def slow_handler(_task_id, _payload):
        time.sleep(0.16)
        assert (
            queue.claim("second-worker", lease_seconds=0.1, department_id="market-intelligence")
            is None
        )
        return {"completed": True}

    worker = DepartmentWorker(
        queue,
        worker_id="primary-worker",
        department_id="market-intelligence",
        handler=slow_handler,
        lease_seconds=0.06,
    )

    result = worker.run_once()

    assert result is not None and result.state == "succeeded"
    snapshot = queue.get("long-task", department_id="market-intelligence")
    assert snapshot.status is TaskStatus.SUCCEEDED


def test_worker_failure_rejects_task_without_leaking_exception_message(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "worker.sqlite")
    add_task(queue, "fail-1", "market-intelligence")

    def fail(_task_id, _payload):
        raise RuntimeError("sensitive upstream response")

    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=fail,
    )
    result = worker.run_once()

    assert result is not None
    assert result.state == "rejected"
    assert result.error_type == "RuntimeError"
    snapshot = queue.get("fail-1", department_id="market-intelligence")
    assert snapshot.status is TaskStatus.QUEUED
    assert "sensitive upstream response" not in (snapshot.last_error or "")


def test_worker_dead_letters_deterministic_non_json_handler_output(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "worker.sqlite")
    add_task(queue, "bad-output", "market-intelligence")
    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=lambda _task_id, _payload: {"not-json": object()},
    )

    result = worker.run_once()

    assert result is not None and result.state == "rejected"
    assert result.error_type == "TypeError"
    assert queue.get("bad-output", department_id="market-intelligence").status is TaskStatus.FAILED


def test_worker_does_not_retry_deterministic_validation_error(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "validation-no-retry.sqlite", max_attempts=5)
    add_task(queue, "invalid-task", "market-intelligence")

    def invalid(_task_id, _payload):
        raise ValueError("invalid market contract")

    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=invalid,
    )
    result = worker.run_once()
    assert result is not None and result.state == "rejected"
    snapshot = queue.get("invalid-task", department_id="market-intelligence")
    assert snapshot.status is TaskStatus.FAILED
    assert snapshot.attempts == 1


def test_worker_run_until_idle_is_bounded(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "worker.sqlite")
    for index in range(5):
        add_task(queue, f"task-{index}", "market-intelligence")
    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=lambda _task_id, _payload: None,
    )

    results = worker.run_until_idle(max_tasks=2)

    assert len(results) == 2
    assert all(item.state == "succeeded" for item in results)
    with pytest.raises(ValueError, match="max_tasks"):
        worker.run_until_idle(max_tasks=0)


def test_dispatcher_routes_handlers_by_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "dispatcher.sqlite")
    add_task(queue, "market-1", "market-intelligence")
    add_task(queue, "quant-1", "quant-research")
    calls = []
    dispatcher = DepartmentDispatcher(
        queue,
        {
            "market-intelligence": lambda task_id, _payload: calls.append(("market", task_id)),
            "quant-research": lambda task_id, _payload: calls.append(("quant", task_id)),
        },
    )

    cycle = dispatcher.run_cycle(max_tasks_per_department=3)

    assert [r.task_id for r in cycle["market-intelligence"]] == ["market-1"]
    assert [r.task_id for r in cycle["quant-research"]] == ["quant-1"]
    assert calls == [("market", "market-1"), ("quant", "quant-1")]
    with pytest.raises(KeyError, match="no handler registered"):
        dispatcher.run_department("execution", max_tasks=1)


def test_supervisor_starts_workers_and_stops_gracefully(tmp_path):
    from threading import Event

    queue = SQLiteTaskQueue(tmp_path / "supervisor.sqlite")
    add_task(queue, "supervised-task", "market-intelligence")
    handled = Event()

    def handler(_task_id, _payload):
        handled.set()
        return {"ok": True}

    supervisor = DepartmentWorkerSupervisor(
        queue,
        {"market-intelligence": handler},
        idle_poll_seconds=0.01,
        max_tasks_per_department=2,
    )
    assert supervisor.snapshot()["market-intelligence"]["state"] == "configured"
    supervisor.start()
    assert handled.wait(2)
    assert supervisor.stop(timeout_seconds=2) is True
    snapshot = supervisor.snapshot()["market-intelligence"]
    assert snapshot["state"] == "stopped"
    assert snapshot["processed"] == 1
    assert snapshot["error_type"] is None
    with pytest.raises(RuntimeError, match="already been started"):
        supervisor.start()


def test_supervisor_is_opt_in_and_enforces_bounded_configuration(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "supervisor-config.sqlite")
    supervisor = DepartmentWorkerSupervisor(
        queue,
        {"market-intelligence": lambda _task_id, _payload: None},
    )
    assert supervisor.snapshot()["market-intelligence"]["state"] == "configured"
    assert supervisor.stop() is True
    with pytest.raises(ValueError, match="idle_poll_seconds"):
        DepartmentWorkerSupervisor(
            queue,
            {"market-intelligence": lambda _task_id, _payload: None},
            idle_poll_seconds=0,
        )
    with pytest.raises(ValueError, match="max_tasks_per_department"):
        DepartmentWorkerSupervisor(
            queue,
            {"market-intelligence": lambda _task_id, _payload: None},
            max_tasks_per_department=0,
        )


def test_dispatcher_requires_at_least_one_registered_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "dispatcher.sqlite")
    with pytest.raises(ValueError, match="at least one"):
        DepartmentDispatcher(queue, {})


@pytest.mark.parametrize(
    ("worker_id", "department_id", "lease_seconds", "handler", "error"),
    [
        ("", "market-intelligence", 30, lambda _task_id, _payload: None, ValueError),
        ("w" * 129, "market-intelligence", 30, lambda _task_id, _payload: None, ValueError),
        ("worker", "", 30, lambda _task_id, _payload: None, ValueError),
        ("worker", "d" * 81, 30, lambda _task_id, _payload: None, ValueError),
        ("worker", "market-intelligence", 0, lambda _task_id, _payload: None, ValueError),
        ("worker", "market-intelligence", 301, lambda _task_id, _payload: None, ValueError),
        ("worker", "market-intelligence", 30, None, TypeError),
    ],
)
def test_worker_rejects_invalid_configuration(
    tmp_path, worker_id, department_id, lease_seconds, handler, error
):
    queue = SQLiteTaskQueue(tmp_path / "invalid-worker.sqlite")
    with pytest.raises(error):
        DepartmentWorker(
            queue,
            worker_id=worker_id,
            department_id=department_id,
            handler=handler,
            lease_seconds=lease_seconds,
        )


def test_worker_rejects_non_mapping_handler_output(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "non-mapping.sqlite")
    add_task(queue, "bad-result", "market-intelligence")
    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=lambda _task_id, _payload: ["not", "a", "mapping"],
    )
    result = worker.run_once()
    assert result is not None and result.state == "rejected"
    assert result.error_type == "TypeError"


def test_worker_retries_until_queue_attempt_limit(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "retry-limit.sqlite", max_attempts=2)
    add_task(queue, "retry-me", "market-intelligence")
    worker = DepartmentWorker(
        queue,
        worker_id="market-worker",
        department_id="market-intelligence",
        handler=lambda _task_id, _payload: (_ for _ in ()).throw(RuntimeError("failed")),
    )
    first = worker.run_once()
    second = worker.run_once()
    assert first is not None and first.state == "rejected"
    assert second is not None and second.state == "rejected"
    assert queue.get("retry-me", department_id="market-intelligence").status is TaskStatus.FAILED


def test_dispatcher_rejects_invalid_department_registration(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "invalid-dispatcher.sqlite")
    with pytest.raises(ValueError, match="department handler keys"):
        DepartmentDispatcher(queue, {"": lambda _task_id, _payload: None})
    with pytest.raises(ValueError, match="department_id"):
        DepartmentDispatcher(queue, {"x" * 81: lambda _task_id, _payload: None})
    with pytest.raises(ValueError, match="lease_seconds"):
        DepartmentDispatcher(
            queue, {"market-intelligence": lambda _task_id, _payload: None}, lease_seconds=0
        )


def test_supervisor_stop_waits_for_inflight_handler_and_can_finish_gracefully(tmp_path):
    from threading import Event

    queue = SQLiteTaskQueue(tmp_path / "supervisor-inflight.sqlite")
    add_task(queue, "inflight-task", "market-intelligence")
    started = Event()
    release = Event()

    def handler(_task_id, _payload):
        started.set()
        assert release.wait(2)
        return {"completed": True}

    supervisor = DepartmentWorkerSupervisor(
        queue,
        {"market-intelligence": handler},
        idle_poll_seconds=0.01,
        max_tasks_per_department=1,
    )
    supervisor.start()
    assert started.wait(2)
    assert supervisor.stop(timeout_seconds=0.01) is False
    assert supervisor.snapshot()["market-intelligence"]["state"] == "stopping"

    release.set()
    assert supervisor.stop(timeout_seconds=2) is True
    snapshot = supervisor.snapshot()["market-intelligence"]
    assert snapshot["state"] == "stopped"
    assert snapshot["processed"] == 1
    assert queue.get("inflight-task").status is TaskStatus.SUCCEEDED
