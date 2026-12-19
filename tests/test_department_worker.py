from datetime import UTC, datetime, timedelta
from threading import Event

import pytest

from akhand_arth.agents import initial_cohort
from akhand_arth.contracts import DepartmentTaskEnvelope, TaskStatus
from akhand_arth.department_credentials import WorkloadCredentialManager
from akhand_arth.department_identity import default_department_access_controller
from akhand_arth.department_output_access import ScopedDepartmentOutputAdapter
from akhand_arth.department_registry import DEFAULT_DEPARTMENT_REGISTRY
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


def test_worker_leaves_enabled_but_unimplemented_department_pending(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope(department_id="market-intelligence"))
    # Only core-research has a registered orchestrator. The other catalogue
    # departments remain queued and are not claimed by this worker.
    worker = DepartmentTaskWorker(
        store, make_router(), poll_seconds=0.1, max_attempts=1
    )

    # No orchestrator is registered for this task's department. It must not be
    # claimed or counted as a failed attempt while that department is being built.
    assert worker.run_once() is False
    assert worker.failed == 0
    assert worker.idle_polls == 1
    saved = store.get("worker-task-001")
    assert saved["status"] == "queued"
    assert saved["attempts"] == 0
    store.close()


def test_worker_persists_running_and_stopped_heartbeats(tmp_path):
    store = make_store(tmp_path)
    worker = DepartmentTaskWorker(store, make_router(), worker_id="core-worker")

    assert worker.run_once() is False
    running = store.get_worker_heartbeats()[0]
    assert running["worker_id"] == "core-worker"
    assert running["department_ids"] == ["core-research"]
    assert running["status"] == "running"

    stop = Event()
    stop.set()
    worker.run_forever(stop)
    stopped = store.get_worker_heartbeats()[0]
    assert stopped["status"] == "stopped"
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



def test_worker_atomically_persists_scoped_output_with_task_completion(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    credentials = WorkloadCredentialManager(
        {"test-key": b"w" * 32},
        "test-key",
        clock=lambda: NOW,
    )
    principal_id = "department-data-core-research"
    adapter = ScopedDepartmentOutputAdapter(
        default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY),
        credentials,
        sink=None,
    )
    router = DepartmentRouter(
        {"core-research": AdvisoryOrchestrator(initial_cohort())},
        clock=lambda: NOW,
        output_adapter=adapter,
        output_credential=credentials.issue(principal_id),
        output_scopes={"core-research": "cross-review.advisory"},
    )
    worker = DepartmentTaskWorker(store, router, worker_id="secured-core-worker")

    assert worker.run_once() is True
    task = store.get("worker-task-001")
    output = store.get_department_output(
        "core-research", "cross-review.advisory", "worker-task-001"
    )
    assert task["status"] == "completed"
    assert output is not None
    assert output["principal_id"] == principal_id
    assert output["credential_id"]
    assert output["payload"]["task_id"] == "worker-task-001"
    store.close()


def test_stale_lease_cannot_commit_department_output(tmp_path):
    store = make_store(tmp_path)
    store.enqueue(make_envelope())
    lease = store.claim_next(now=NOW, lease_seconds=1)
    assert lease is not None
    credentials = WorkloadCredentialManager(
        {"test-key": b"w" * 32},
        "test-key",
        clock=lambda: NOW,
    )
    adapter = ScopedDepartmentOutputAdapter(
        default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY),
        credentials,
        sink=None,
    )
    prepared = adapter.prepare(
        workload_credential=credentials.issue("department-data-core-research"),
        principal_id="department-data-core-research",
        department_id="core-research",
        output_scope="cross-review.advisory",
        record_id="worker-task-001",
        payload={"task_id": "worker-task-001", "advisory_only": True},
        now=NOW,
    )
    with pytest.raises(ValueError, match="stale, expired"):
        store.complete_with_output(
            "worker-task-001",
            prepared,
            lease_token=lease.lease_token,
            now=NOW + timedelta(seconds=2),
        )
    assert store.get_department_output(
        "core-research", "cross-review.advisory", "worker-task-001"
    ) is None
    assert store.get("worker-task-001")["status"] == "running"
    store.close()
