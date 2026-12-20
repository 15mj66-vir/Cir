from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.department_workers import DepartmentDispatcher, DepartmentWorker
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


def test_worker_rejects_non_json_handler_output_and_retries(tmp_path):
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
    assert queue.get("bad-output", department_id="market-intelligence").status is TaskStatus.QUEUED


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


def test_dispatcher_requires_at_least_one_registered_department(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "dispatcher.sqlite")
    with pytest.raises(ValueError, match="at least one"):
        DepartmentDispatcher(queue, {})
