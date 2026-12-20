from datetime import UTC, datetime, timedelta
from threading import Event, Thread
from types import SimpleNamespace

import pytest

from akhand_arth.agents import initial_cohort
from akhand_arth.contracts import DepartmentTaskEnvelope, TaskStatus
from akhand_arth.department_router import DepartmentRouter
from akhand_arth.department_task_store import SqliteDepartmentTaskStore
from akhand_arth.department_worker import DepartmentTaskWorker
from akhand_arth.orchestration import AdvisoryOrchestrator

NOW = datetime.now(UTC)


def make_envelope(**changes):
    body = {
        "department_id": "core-research",
        "task_id": "worker-task-001",
        "correlation_id": "worker-corr-001",
        "schema_version": "1.0",
        "created_at": NOW,
        "expires_at": NOW + timedelta(minutes=5),
        "status": TaskStatus.QUEUED,
        "payload": {
            "objective": "Assess the market regime",
            "instrument": "NIFTY",
            "context": {},
        },
    }
    return DepartmentTaskEnvelope(**(body | changes))


def make_store(tmp_path):
    return SqliteDepartmentTaskStore(tmp_path / "department_tasks.db")


def make_router():
    return DepartmentRouter(
        {"core-research": AdvisoryOrchestrator(initial_cohort())},
        clock=lambda: NOW,
    )


def test_worker_processes_one_task_and_then_reports_idle(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    worker = DepartmentTaskWorker(store, make_router(), poll_seconds=0.1)

    assert worker.run_once() is True
    assert worker.completed == 1
    assert worker.failed == 0
    assert store.get("worker-task-001")["status"] == "completed"

    assert worker.run_once() is False
    assert worker.idle_polls == 1
    store.close()


def test_worker_records_failed_attempt_and_keeps_running(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    wrong_router = DepartmentRouter(
        {"another-department": AdvisoryOrchestrator(initial_cohort())},
        clock=lambda: NOW,
    )
    worker = DepartmentTaskWorker(
        store, wrong_router, poll_seconds=0.1, max_attempts=1
    )

    assert worker.run_once() is True
    assert worker.failed == 1
    assert "not registered" in worker.last_error
    assert store.get("worker-task-001")["status"] == "failed"
    store.close()


def test_worker_respects_stop_event_before_polling(tmp_path):
    store = make_store(tmp_path)
    worker = DepartmentTaskWorker(store, make_router())
    stop = Event()
    stop.set()

    worker.run_forever(stop)

    assert worker.idle_polls == 0
    assert worker.completed == 0
    store.close()


def test_worker_stops_after_inflight_dispatch_without_claiming_another_task():
    started = Event()
    release = Event()

    class BlockingRouter:
        calls = 0

        def dispatch_next(self, store, *, lease_seconds, max_attempts):
            self.calls += 1
            started.set()
            assert release.wait(timeout=3)
            return SimpleNamespace(
                department_id="core-research",
                task_id="inflight-task",
                correlation_id="inflight-correlation",
            )

    router = BlockingRouter()
    worker = DepartmentTaskWorker(object(), router, poll_seconds=0.05)
    stop = Event()
    thread = Thread(target=worker.run_forever, args=(stop,))
    thread.start()

    assert started.wait(timeout=3)
    stop.set()
    release.set()
    thread.join(timeout=3)

    assert not thread.is_alive()
    assert router.calls == 1
    assert worker.completed == 1
    assert worker.failed == 0


@pytest.mark.parametrize(
    "kwargs",
    [
        {"poll_seconds": 0.01},
        {"poll_seconds": 61},
        {"lease_seconds": 0},
        {"lease_seconds": 3601},
        {"max_attempts": 0},
        {"max_attempts": 21},
    ],
)
def test_worker_rejects_unbounded_configuration(tmp_path, kwargs):
    store = make_store(tmp_path)
    with pytest.raises(ValueError):
        DepartmentTaskWorker(store, make_router(), **kwargs)
    store.close()
