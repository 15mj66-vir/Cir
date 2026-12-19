from datetime import UTC, datetime, timedelta
from time import sleep

import pytest

from akhand_arth.contracts import (
    AgentFinding,
    DepartmentTaskEnvelope,
    Stance,
    TaskStatus,
)
from akhand_arth.department_orchestrators import DepartmentOrchestratorRegistry
from akhand_arth.department_registry import DepartmentRegistry
from akhand_arth.department_router import DepartmentRouter
from akhand_arth.department_task_store import SqliteDepartmentTaskStore
from akhand_arth.orchestration import AdvisoryOrchestrator

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def envelope(**changes):
    body = {
        "department_id": "market-intelligence",
        "task_id": "task-001",
        "correlation_id": "corr-001",
        "schema_version": "1.0",
        "source_refs": ["feed:quote-001"],
        "created_at": NOW - timedelta(seconds=1),
        "expires_at": NOW + timedelta(minutes=5),
        "status": TaskStatus.QUEUED,
        "payload": {
            "objective": "Assess NIFTY market regime",
            "instrument": "NIFTY",
            "context": {"sample": True},
        },
    }
    return DepartmentTaskEnvelope(**(body | changes))


def test_registry():
    return DepartmentRegistry(
        enabled_departments=frozenset({"market-intelligence", "technical-analysis"})
    )


def orchestrator():
    def runner(task):
        assert task.task_id == "task-001"
        assert task.objective == "Assess NIFTY market regime"
        assert task.instrument == "NIFTY"
        assert task.context == {"sample": True}
        return AgentFinding(
            agent_id="market-intelligence",
            summary="advisory only",
            stance=Stance.NEUTRAL,
            confidence=0.5,
        )

    return AdvisoryOrchestrator({"market-intelligence": runner})


def test_router_dispatches_only_to_registered_department_and_preserves_correlation():
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    result = router.dispatch(envelope(), now=NOW)
    assert result.department_id == "market-intelligence"
    assert result.task_id == "task-001"
    assert result.correlation_id == "corr-001"
    assert result.source_refs == ["feed:quote-001"]
    assert result.runs[0].finding.advisory_only is True


@pytest.mark.parametrize("status", [
    TaskStatus.RUNNING,
    TaskStatus.COMPLETED,
    TaskStatus.FAILED,
    TaskStatus.CANCELLED,
    TaskStatus.EXPIRED,
])
def test_router_rejects_non_queued_tasks(status):
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    with pytest.raises(ValueError, match="not dispatchable"):
        router.dispatch(envelope(status=status), now=NOW)


def test_router_rejects_expired_envelope():
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    with pytest.raises(ValueError, match="expired"):
        router.dispatch(envelope(expires_at=NOW), now=NOW)


def test_router_rejects_catalogued_but_disabled_department():
    disabled_registry = DepartmentRegistry(
        enabled_departments=frozenset({"technical-analysis"})
    )
    with pytest.raises(ValueError, match="disabled"):
        DepartmentRouter(
            {"market-intelligence": orchestrator()}, registry=disabled_registry
        )


def test_router_rejects_unknown_department():
    router = DepartmentRouter({"technical-analysis": orchestrator()}, registry=test_registry())
    with pytest.raises(ValueError, match="not registered"):
        router.dispatch(envelope(), now=NOW)


def test_router_rejects_unknown_schema_version():
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    with pytest.raises(ValueError, match="unsupported department task schema"):
        router.dispatch(envelope(schema_version="2.0"), now=NOW)


def test_router_rejects_undeclared_payload_keys():
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    body = envelope().model_dump()
    body["payload"]["broker_order"] = {"side": "BUY"}
    bad = DepartmentTaskEnvelope.model_validate(body)
    with pytest.raises(ValueError, match="unsupported task payload keys"):
        router.dispatch(bad, now=NOW)


def test_router_requires_objective_and_object_context():
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    with pytest.raises(ValueError, match="objective"):
        router.dispatch(envelope(payload={"objective": " "}), now=NOW)
    with pytest.raises(ValueError, match="context"):
        router.dispatch(envelope(payload={"objective": "research", "context": []}), now=NOW)


def test_router_claims_and_completes_persisted_task(tmp_path):
    store = SqliteDepartmentTaskStore(tmp_path / "tasks.db")
    store.enqueue(envelope())
    router = DepartmentRouter({"market-intelligence": orchestrator()}, registry=test_registry())
    result = router.dispatch_next(store, now=NOW)
    assert result.correlation_id == "corr-001"
    saved = store.get("task-001")
    assert saved["status"] == "completed"
    assert saved["result"]["correlation_id"] == "corr-001"
    store.close()


def test_router_leaves_enabled_but_unimplemented_department_queued(tmp_path):
    store = SqliteDepartmentTaskStore(tmp_path / "tasks.db")
    store.enqueue(envelope())
    router = DepartmentRouter(
        {"technical-analysis": orchestrator()}, registry=test_registry()
    )
    # A worker only claims departments with a registered orchestrator. An enabled
    # department awaiting implementation must remain queued, not be marked failed.
    assert router.dispatch_next(store, now=NOW, max_attempts=1) is None
    saved = store.get("task-001")
    assert saved["status"] == "queued"
    assert saved["attempts"] == 0
    store.close()



def test_router_renews_lease_during_long_running_agent_dispatch(tmp_path):
    store = SqliteDepartmentTaskStore(tmp_path / "tasks.db")
    started = datetime.now(UTC)
    store.enqueue(
        envelope(
            created_at=started - timedelta(seconds=1),
            expires_at=started + timedelta(seconds=20),
        )
    )
    observed_deadlines = []

    def slow_runner(task):
        sleep(1.3)
        observed_deadlines.append(
            datetime.fromisoformat(store.get(task.task_id)["lease_until"])
        )
        return AgentFinding(
            agent_id="market-intelligence",
            summary="long-running advisory analysis",
            stance=Stance.NEUTRAL,
            confidence=0.5,
        )

    router = DepartmentRouter(
        {"market-intelligence": AdvisoryOrchestrator({"market-intelligence": slow_runner})},
        registry=test_registry(),
    )
    result = router.dispatch_next(
        store, lease_seconds=1, worker_id="long-running-worker"
    )
    assert result is not None
    assert result.task_id == "task-001"
    assert observed_deadlines[0] > started + timedelta(seconds=1)
    heartbeat = store.get_worker_heartbeats()[0]
    assert heartbeat["worker_id"] == "long-running-worker"
    assert heartbeat["status"] == "running"
    assert store.get("task-001")["status"] == "completed"
    assert store.get("task-001")["attempts"] == 1
    store.close()



def test_orchestrator_registry_reports_implementation_separately_from_intake():
    implementations = DepartmentOrchestratorRegistry(
        {"market-intelligence": orchestrator()}, departments=test_registry()
    )
    snapshot = implementations.snapshot()
    assert implementations.department_ids == frozenset({"market-intelligence"})
    assert snapshot["market-intelligence"] == {
        "enabled_for_intake": True,
        "orchestrator_registered": True,
        "agent_runner_count": 1,
    }
    assert snapshot["technical-analysis"] == {
        "enabled_for_intake": True,
        "orchestrator_registered": False,
        "agent_runner_count": 0,
    }


def test_orchestrator_registry_rejects_unknown_department():
    with pytest.raises(ValueError, match="not registered"):
        DepartmentOrchestratorRegistry(
            {"unlisted-team": orchestrator()}, departments=test_registry()
        )


def test_orchestrator_registry_rejects_disabled_department():
    disabled = DepartmentRegistry(
        enabled_departments=frozenset({"technical-analysis"})
    )
    with pytest.raises(ValueError, match="disabled"):
        DepartmentOrchestratorRegistry(
            {"market-intelligence": orchestrator()}, departments=disabled
        )


def test_orchestrator_registry_rejects_empty_or_duplicate_registration():
    registry = DepartmentOrchestratorRegistry(departments=test_registry())
    empty = AdvisoryOrchestrator({})
    with pytest.raises(ValueError, match="no agent runners"):
        registry.register("market-intelligence", empty)
    registry.register("market-intelligence", orchestrator())
    with pytest.raises(ValueError, match="already registered"):
        registry.register("market-intelligence", orchestrator())


def test_router_accepts_validated_orchestrator_registry():
    implementations = DepartmentOrchestratorRegistry(
        {"market-intelligence": orchestrator()}, departments=test_registry()
    )
    router = DepartmentRouter(implementations)
    assert router.registered_department_ids == frozenset({"market-intelligence"})
    result = router.dispatch(envelope(), now=NOW)
    assert result.department_id == "market-intelligence"
