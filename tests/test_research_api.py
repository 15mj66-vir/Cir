import pytest

OWNER_TOKEN = "o" * 40
AUTH = {"Authorization": f"Bearer {OWNER_TOKEN}"}


def research_payload(clock):
    import datetime

    bars = []
    for index in range(25):
        close = 100 + index
        bars.append(
            {
                "timestamp": (clock.now - datetime.timedelta(minutes=25 - index)).isoformat(),
                "open": close - 0.5,
                "high": close + 1,
                "low": close - 1,
                "close": close,
                "volume": 1000 + index * 10,
            }
        )
    return {
        "task_id": "market-task-api-1",
        "correlation_id": "api-correlation-1",
        "market_input": {
            "instrument": "NIFTY",
            "timeframe": "5m",
            "source_ref": "feed:test:nifty:sequence-001",
            "bars": bars,
        },
        "source_refs": ["feed:test:nifty:sequence-001"],
        "risk_request": {
            "capital": 2_000_000,
            "risk_fraction": 0.005,
            "entry_price": 125,
            "stop_price": 123,
            "side": "buy",
            "quantity_multiplier": 1,
            "estimated_round_trip_cost": 100,
            "estimated_cost_per_unit": 0,
        },
    }


def make_client(tmp_path, costs, clock, department_authorizer=None):
    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app

    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={
            "max_open_risk": 20_000,
            "max_open_trades": 2,
            "max_daily_loss": 10_000,
        },
        owner="owner",
    )
    return TestClient(
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path,
            clock=clock,
            department_authorizer=department_authorizer,
        )
    )


def test_research_api_requires_owner_token(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    response = client.post(
        "/v1/research/runs",
        json=research_payload(clock),
    )
    assert response.status_code == 401
    assert client.post(
        "/v1/research/worker/cycle",
        json={},
    ).status_code == 401


def test_research_api_runs_three_departments_and_persists_evidence(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    accepted = client.post(
        "/v1/research/runs",
        headers=AUTH,
        json=research_payload(clock),
    )
    assert accepted.status_code == 202, accepted.text
    assert accepted.json()["accepted"] is True
    assert accepted.json()["paper_only"] is True
    assert accepted.json()["execution_authorized"] is False

    processed = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 1},
    )
    assert processed.status_code == 200, processed.text
    departments = processed.json()["departments"]
    expected = ["market-intelligence", "quant-research", "risk-guardian"]
    assert all(departments[name][0]["state"] == "succeeded" for name in expected)

    result = client.get(
        "/v1/research/runs/api-correlation-1",
        headers=AUTH,
    )
    assert result.status_code == 200
    body = result.json()
    assert body["complete"] is True
    assert {item["department_id"] for item in body["artifacts"]} == set(expected)
    risk_artifact = next(
        item for item in body["artifacts"] if item["department_id"] == "risk-guardian"
    )
    assert risk_artifact["payload"]["requires_human_yes_no"] is True
    assert risk_artifact["payload"]["paper_only"] is True
    assert client.get("/v1/paper/state", headers=AUTH).json()["orders"] == []


def test_research_worker_health_reports_only_registered_handlers_and_queue_counts(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)

    before = client.get("/v1/research/workers/health", headers=AUTH)
    assert before.status_code == 200, before.text
    body = before.json()
    assert body["configured_handler_count"] == 3
    assert body["catalogue_only_departments_are_excluded"] is True
    assert body["payloads_exposed"] is False
    assert body["paper_only"] is True
    assert body["execution_authorized"] is False
    assert {item["department_id"] for item in body["departments"]} == {
        "market-intelligence", "quant-research", "risk-guardian"
    }
    assert all(item["handler_registered"] for item in body["departments"])
    assert all(item["runtime_state"] == "registered_not_running" for item in body["departments"])
    assert all(item["task_counts"]["queued"] == 0 for item in body["departments"])

    accepted = client.post(
        "/v1/research/runs", headers=AUTH, json=research_payload(clock)
    )
    assert accepted.status_code == 202, accepted.text
    queued = client.get("/v1/research/workers/health", headers=AUTH).json()
    market = next(
        item for item in queued["departments"]
        if item["department_id"] == "market-intelligence"
    )
    assert market["task_counts"]["queued"] == 1


def test_research_worker_health_requires_owner_auth(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    assert client.get("/v1/research/workers/health").status_code == 401


def test_research_api_rejects_naive_expiry_timestamp(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    payload = research_payload(clock)
    payload["expires_at"] = "2026-12-20T14:00:00"

    response = client.post("/v1/research/runs", headers=AUTH, json=payload)

    assert response.status_code == 422
    assert "expires_at must include a timezone offset" in response.text


def test_research_api_rejects_undeclared_market_source(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    payload = research_payload(clock)
    payload["source_refs"] = ["feed:another-source"]

    response = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert response.status_code == 422
    assert "must be declared" in response.json()["detail"]


def test_research_api_bounds_worker_cycle(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    response = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 6},
    )
    assert response.status_code == 422

    
def test_research_pipeline_artifacts_are_readable_through_scoped_host_api(
    tmp_path, costs, clock
):
    from akhand_arth.department_auth import (
        DepartmentAuthorizer,
        DepartmentPermission,
        DepartmentWorkerCredential,
    )

    worker_token = "w" * 40
    authorizer = DepartmentAuthorizer(
        [
            DepartmentWorkerCredential(
                worker_id="market-reader",
                token=worker_token,
                departments=frozenset({"market-intelligence"}),
                permissions=frozenset({DepartmentPermission.READ}),
            )
        ]
    )
    client = make_client(tmp_path, costs, clock, department_authorizer=authorizer)

    accepted = client.post(
        "/v1/research/runs", headers=AUTH, json=research_payload(clock)
    )
    assert accepted.status_code == 202, accepted.text
    processed = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 1},
    )
    assert processed.status_code == 200, processed.text
    result = client.get("/v1/research/runs/api-correlation-1", headers=AUTH)
    assert result.status_code == 200, result.text
    market_artifact = next(
        item
        for item in result.json()["artifacts"]
        if item["department_id"] == "market-intelligence"
    )

    path = (
        "/v1/departments/market-intelligence/artifacts/"
        + market_artifact["artifact_id"]
    )
    worker_read = client.get(
        path, headers={"Authorization": "Bearer " + worker_token}
    )
    assert worker_read.status_code == 200, worker_read.text
    assert worker_read.json()["artifact_id"] == market_artifact["artifact_id"]
    assert client.get(path, headers=AUTH).status_code == 403

    # The same pipeline-backed store must enforce department boundaries for
    # both direct artifact reads and correlation listings.
    quant_artifact = next(
        item
        for item in result.json()["artifacts"]
        if item["department_id"] == "quant-research"
    )
    quant_path = (
        "/v1/departments/market-intelligence/artifacts/"
        + quant_artifact["artifact_id"]
    )
    quant_read = client.get(
        quant_path, headers={"Authorization": "Bearer " + worker_token}
    )
    assert quant_read.status_code == 404

    listed = client.get(
        "/v1/departments/market-intelligence/correlations/"
        "api-correlation-1/artifacts",
        headers={"Authorization": "Bearer " + worker_token},
    )
    assert listed.status_code == 200, listed.text
    assert [item["department_id"] for item in listed.json()["artifacts"]] == [
        "market-intelligence"
    ]



def test_agent_review_is_advisory_and_risk_veto_fails_closed(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    payload = {
        "task_id": "advisory-review-1",
        "objective": "Review NIFTY market evidence",
        "instrument": "NIFTY",
        "source_ref": "feed:test:nifty:sequence-002",
        "source_refs": ["feed:test:nifty:sequence-002"],
        "risk_request": {
            "capital": 2_000_000,
            "risk_fraction": 0.005,
            "entry_price": 125,
            "stop_price": 123,
            "side": "buy",
            "estimated_round_trip_cost": 100,
        },
        "data_problems": ["market feed is stale"],
    }

    response = client.post("/v1/agents/review", headers=AUTH, json=payload)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["paper_only"] is True
    assert body["execution_authorized"] is False
    assert body["human_approval_required"] is True
    assert body["review"]["consensus"]["stance"] == "abstain"
    assert body["review"]["consensus"]["vetoed"] is True
    assert client.get("/v1/paper/state", headers=AUTH).json()["orders"] == []


def test_agent_review_rejects_undeclared_source_reference(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    payload = {
        "task_id": "advisory-review-2",
        "objective": "Review market evidence",
        "instrument": "NIFTY",
        "source_ref": "feed:primary",
        "source_refs": ["feed:other"],
        "risk_request": {
            "capital": 2_000_000,
            "entry_price": 125,
            "stop_price": 123,
        },
    }

    response = client.post("/v1/agents/review", headers=AUTH, json=payload)

    assert response.status_code == 422
    assert "primary source_ref must be declared" in response.text



def test_agent_registry_endpoint_reports_catalogue_separately_from_working_agents(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)

    response = client.get("/v1/agents/registry", headers=AUTH)

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["logical_roles"] == 500
    assert len(body["departments"]) == 20
    assert set(body["departments"].values()) == {25}
    assert body["catalogue_enabled_roles"] == 0
    assert {agent["agent_id"] for agent in body["working_specialists"]} == {
        "market-intelligence",
        "microstructure",
        "risk-review",
    }
    assert body["execution_permissions"] == {
        "broker_order": False,
        "live_execution": False,
        "risk_override": False,
    }
    assert body["paper_only"] is True


def test_agent_registry_endpoint_requires_owner_auth(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)

    response = client.get("/v1/agents/registry")

    assert response.status_code == 401



def test_agent_department_registry_returns_only_scoped_disabled_roles(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)

    response = client.get(
        "/v1/agents/registry/Risk%20Management",
        headers=AUTH,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["department_id"] == "Risk Management"
    assert body["role_count"] == 25
    assert len(body["roles"]) == 25
    assert all(role["enabled"] is False for role in body["roles"])
    assert all(role["status"] == "defined_not_deployed" for role in body["roles"])
    assert all(role["requires_evidence"] for role in body["roles"])
    assert all(role["requires_independent_review"] for role in body["roles"])
    assert all(role["permissions"]["broker_order"] is False for role in body["roles"])
    assert all(role["permissions"]["live_execution"] is False for role in body["roles"])
    assert all(role["permissions"]["risk_override"] is False for role in body["roles"])
    assert body["paper_only"] is True


def test_agent_department_registry_rejects_unknown_department(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)

    response = client.get(
        "/v1/agents/registry/not-a-department",
        headers=AUTH,
    )

    assert response.status_code == 404


def test_agent_department_registry_requires_owner_auth(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)

    response = client.get("/v1/agents/registry/Risk%20Management")

    assert response.status_code == 401



@pytest.mark.parametrize(
    ("department", "handler_id", "implemented"),
    [
        ("Market Intelligence", "market-intelligence", True),
        ("Quantitative Research", "quant-research", True),
        ("Risk Management", "risk-guardian", True),
        ("Options Intelligence", None, False),
    ],
)
def test_department_routing_is_explicit_bounded_and_non_activating(
    tmp_path, costs, clock, department, handler_id, implemented
):
    client = make_client(tmp_path, costs, clock)

    response = client.get(
        f"/v1/agents/registry/{department}/routing/3",
        headers=AUTH,
    )

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["department"] == department
    assert body["handler_id"] == handler_id
    assert body["implemented"] is implemented
    assert body["activation_performed"] is False
    assert body["execution_authorized"] is False
    assert body["paper_only"] is True
    assert body["cohort_limit"] == 3
    assert len(body["candidate_roles"]) == 3
    assert all(role["enabled"] is False for role in body["candidate_roles"])


def test_department_routing_rejects_invalid_limit_and_unknown_department(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)

    assert client.get(
        "/v1/agents/registry/Market%20Intelligence/routing/6",
        headers=AUTH,
    ).status_code == 422
    assert client.get(
        "/v1/agents/registry/Unknown/routing/3",
        headers=AUTH,
    ).status_code == 404


def test_department_routing_requires_owner_auth(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)

    response = client.get(
        "/v1/agents/registry/Market%20Intelligence/routing/3"
    )

    assert response.status_code == 401



def test_research_worker_audit_endpoint_is_authenticated_and_redacted(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    payload = research_payload(clock)
    payload["task_id"] = "audit-api-task"
    payload["correlation_id"] = "audit-api-correlation"
    response = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert response.status_code == 202, response.text

    audit = client.get(
        "/v1/research/workers/audit?task_id=audit-api-task",
        headers=AUTH,
    )
    assert audit.status_code == 200, audit.text
    body = audit.json()
    assert body["count"] == 1
    assert body["events"][0]["event_type"] == "task_enqueued"
    assert body["payloads_exposed"] is False
    assert body["lease_tokens_exposed"] is False
    assert body["paper_only"] is True
    assert "instrument" not in str(body)
    assert all("lease_token" not in str(event) for event in body["events"])

    assert client.get("/v1/research/workers/audit").status_code == 401



def test_research_worker_audit_endpoint_filters_and_bounds_results(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    assert client.get(
        "/v1/research/workers/audit?limit=1001",
        headers=AUTH,
    ).status_code == 422
    assert client.get(
        "/v1/research/workers/audit?department_id=unknown",
        headers=AUTH,
    ).json()["count"] == 0



def test_research_worker_dead_letters_endpoint_is_authenticated_and_redacted(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    assert client.get("/v1/research/workers/dead-letters").status_code == 401
    response = client.get(
        "/v1/research/workers/dead-letters?limit=1001",
        headers=AUTH,
    )
    assert response.status_code == 422

    empty = client.get("/v1/research/workers/dead-letters", headers=AUTH)
    assert empty.status_code == 200, empty.text
    body = empty.json()
    assert body["count"] == 0
    assert body["raw_errors_exposed"] is False
    assert body["payloads_exposed"] is False
    assert body["paper_only"] is True



def test_risk_veto_through_api_never_creates_paper_orders(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    payload = research_payload(clock)
    payload["task_id"] = "market-task-api-risk-veto"
    payload["correlation_id"] = "api-correlation-risk-veto"
    payload["risk_request"]["risk_fraction"] = 0.005
    payload["risk_request"]["estimated_round_trip_cost"] = 10000

    accepted = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert accepted.status_code == 202, accepted.text
    processed = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 1},
    )
    assert processed.status_code == 200, processed.text

    result = client.get(
        "/v1/research/runs/api-correlation-risk-veto",
        headers=AUTH,
    )
    assert result.status_code == 200
    risk = next(
        item for item in result.json()["artifacts"]
        if item["department_id"] == "risk-guardian"
    )
    assert risk["payload"]["decision"] == "veto"
    assert risk["payload"]["paper_only"] is True
    assert risk["payload"]["requires_human_yes_no"] is True
    paper_state = client.get("/v1/paper/state", headers=AUTH).json()
    assert paper_state["orders"] == []
    assert paper_state["positions"] == []



def test_research_worker_health_tracks_completed_queue_state_without_claiming_runtime(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    payload = research_payload(clock)
    payload["task_id"] = "health-lifecycle-market-task"
    payload["correlation_id"] = "health-lifecycle-correlation"

    accepted = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert accepted.status_code == 202, accepted.text

    before = client.get("/v1/research/workers/health", headers=AUTH)
    assert before.status_code == 200, before.text
    queued = {
        item["department_id"]: item
        for item in before.json()["departments"]
    }
    assert queued["market-intelligence"]["task_counts"]["queued"] == 1
    assert queued["market-intelligence"]["task_counts"]["succeeded"] == 0
    assert queued["market-intelligence"]["runtime_state"] == "registered_not_running"
    assert queued["market-intelligence"]["process_supervisor_configured"] is False

    processed = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 1},
    )
    assert processed.status_code == 200, processed.text

    after = client.get("/v1/research/workers/health", headers=AUTH)
    assert after.status_code == 200, after.text
    departments = {
        item["department_id"]: item
        for item in after.json()["departments"]
    }
    assert set(departments) == {
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    }
    for department in departments.values():
        counts = department["task_counts"]
        assert counts["queued"] == 0
        assert counts["leased"] == 0
        assert counts["succeeded"] == 1
        assert counts["failed"] == 0
        assert counts["expired"] == 0
        # A synchronous cycle is complete; no background supervisor was started.
        assert department["runtime_state"] == "registered_not_running"
        assert department["process_supervisor_configured"] is False
    body = after.json()
    assert body["configured_handler_count"] == 3
    assert body["catalogue_only_departments_are_excluded"] is True
    assert body["payloads_exposed"] is False
    assert body["paper_only"] is True
    assert body["execution_authorized"] is False



def test_dead_letter_monitoring_endpoint_filters_department_and_redacts_payload(
    tmp_path, costs, clock
):
    from datetime import timedelta

    from akhand_arth.contracts import DepartmentTaskEnvelope
    from akhand_arth.sqlite_task_queue import SQLiteTaskQueue

    research_queue = SQLiteTaskQueue(
        tmp_path / "injected-research-queue.sqlite",
        max_attempts=1,
        clock=clock,
    )
    task = DepartmentTaskEnvelope(
        task_id="market-dead-letter-api",
        department_id="market-intelligence",
        correlation_id="dead-letter-api-correlation",
        created_at=clock.now,
        expires_at=clock.now + timedelta(minutes=5),
        source_refs=["feed:test:nifty:sequence-003"],
        payload={"instrument": "NIFTY", "sensitive_detail": "must-not-leak"},
    )
    research_queue.enqueue(task)
    lease = research_queue.claim("market-worker")
    assert lease is not None
    research_queue.reject(lease, "private internal diagnostic", retryable=False)

    # create_app must be given the same durable queue instance used to seed the
    # terminal task; use a separately-created app client for this injection.
    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app

    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={
            "max_open_risk": 20_000,
            "max_open_trades": 2,
            "max_daily_loss": 10_000,
        },
        owner="owner",
    )
    client = TestClient(
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path,
            clock=clock,
            research_queue=research_queue,
        )
    )

    response = client.get(
        "/v1/research/workers/dead-letters?department_id=market-intelligence",
        headers=AUTH,
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    assert body["dead_letters"][0]["task_id"] == "market-dead-letter-api"
    assert body["dead_letters"][0]["status"] == "failed"
    assert body["dead_letters"][0]["attempts"] == 1
    assert body["raw_errors_exposed"] is False
    assert body["payloads_exposed"] is False
    assert "private internal diagnostic" not in response.text
    assert "must-not-leak" not in response.text

    other_department = client.get(
        "/v1/research/workers/dead-letters?department_id=quant-research",
        headers=AUTH,
    )
    assert other_department.status_code == 200
    assert other_department.json()["count"] == 0



def test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch(
    tmp_path, costs, clock
):
    import time

    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app
    from akhand_arth.department_workers import DepartmentWorkerSupervisor
    from akhand_arth.research_artifacts import ResearchArtifactStore
    from akhand_arth.research_pipeline import ResearchDepartmentPipeline
    from akhand_arth.sqlite_task_queue import SQLiteTaskQueue

    queue = SQLiteTaskQueue(tmp_path / "supervised-research.sqlite", clock=clock)
    artifacts = ResearchArtifactStore(tmp_path / "supervised-artifacts.sqlite")
    pipeline = ResearchDepartmentPipeline(queue, artifacts, clock=clock)
    supervisor = DepartmentWorkerSupervisor(
        queue,
        pipeline.handlers(),
        idle_poll_seconds=0.01,
        max_tasks_per_department=5,
    )
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={
            "max_open_risk": 20_000,
            "max_open_trades": 2,
            "max_daily_loss": 10_000,
        },
        owner="owner",
    )
    client = TestClient(
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path,
            clock=clock,
            research_queue=queue,
            research_supervisor=supervisor,
            research_artifact_store=artifacts,
        )
    )

    configured = client.get("/v1/research/workers/health", headers=AUTH)
    assert configured.status_code == 200, configured.text
    assert all(
        item["process_supervisor_configured"] is True
        and item["runtime_state"] == "configured"
        and item["supervisor_processed"] == 0
        and item["supervisor_error_type"] is None
        for item in configured.json()["departments"]
    )

    accepted = client.post(
        "/v1/research/runs",
        headers=AUTH,
        json=research_payload(clock),
    )
    assert accepted.status_code == 202, accepted.text
    supervisor.start()

    deadline = time.monotonic() + 3
    while time.monotonic() < deadline:
        state = client.get("/v1/research/workers/health", headers=AUTH).json()
        if all(
            item["task_counts"]["succeeded"] == 1
            for item in state["departments"]
        ):
            break
        time.sleep(0.01)
    else:
        supervisor.stop(timeout_seconds=2)
        pytest.fail("supervisor did not complete the three-department pipeline")

    assert client.get(
        "/v1/research/runs/api-correlation-1", headers=AUTH
    ).json()["complete"] is True
    assert supervisor.stop(timeout_seconds=2) is True

    stopped = client.get("/v1/research/workers/health", headers=AUTH)
    assert stopped.status_code == 200, stopped.text
    for item in stopped.json()["departments"]:
        assert item["runtime_state"] == "stopped"
        assert item["process_supervisor_configured"] is True
        assert item["supervisor_processed"] == 1
        assert item["supervisor_error_type"] is None
        assert item["task_counts"]["succeeded"] == 1
    assert stopped.json()["paper_only"] is True
    assert stopped.json()["execution_authorized"] is False

    # Reopen the same durable artifact database to verify supervisor output
    # survives store/process recreation and remains readable through the API.
    reopened_artifacts = ResearchArtifactStore(
        tmp_path / "supervised-artifacts.sqlite"
    )
    persisted = reopened_artifacts.list_correlation("api-correlation-1")
    assert len(persisted) == 3
    assert {item.department_id for item in persisted} == {
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    }
    reopened_client = TestClient(
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path,
            clock=clock,
            research_queue=queue,
            research_artifact_store=reopened_artifacts,
        )
    )
    reopened_result = reopened_client.get(
        "/v1/research/runs/api-correlation-1", headers=AUTH
    )
    assert reopened_result.status_code == 200, reopened_result.text
    assert reopened_result.json()["complete"] is True
    assert len(reopened_result.json()["artifacts"]) == 3

    mismatched = DepartmentWorkerSupervisor(
        queue,
        {"catalogue-only": lambda _task_id, _payload: None},
    )
    with pytest.raises(ValueError, match="departments must match"):
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path / "mismatch",
            clock=clock,
            research_supervisor=mismatched,
        )



def test_worker_health_redacts_supervisor_thread_failure_type_only(
    tmp_path, costs, clock, monkeypatch
):
    import time

    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app
    from akhand_arth.department_workers import DepartmentWorkerSupervisor
    from akhand_arth.research_artifacts import ResearchArtifactStore
    from akhand_arth.research_pipeline import ResearchDepartmentPipeline
    from akhand_arth.sqlite_task_queue import SQLiteTaskQueue

    queue = SQLiteTaskQueue(tmp_path / "supervisor-failure.sqlite", clock=clock)
    pipeline = ResearchDepartmentPipeline(
        queue,
        ResearchArtifactStore(tmp_path / "supervisor-failure-artifacts.sqlite"),
        clock=clock,
    )
    supervisor = DepartmentWorkerSupervisor(
        queue,
        pipeline.handlers(),
        idle_poll_seconds=0.01,
    )

    def broken_claim(*_args, **_kwargs):
        raise RuntimeError("sensitive database connection string")

    monkeypatch.setattr(queue, "claim", broken_claim)
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={
            "max_open_risk": 20_000,
            "max_open_trades": 2,
            "max_daily_loss": 10_000,
        },
        owner="owner",
    )
    client = TestClient(
        create_app(
            settings,
            OWNER_TOKEN,
            tmp_path,
            clock=clock,
            research_queue=queue,
            research_supervisor=supervisor,
        )
    )

    supervisor.start()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline:
        response = client.get("/v1/research/workers/health", headers=AUTH)
        assert response.status_code == 200, response.text
        if all(
            item["runtime_state"] == "failed"
            for item in response.json()["departments"]
        ):
            break
        time.sleep(0.01)
    else:
        supervisor.stop(timeout_seconds=2)
        pytest.fail("supervisor failure state was not surfaced")

    body = response.json()
    assert all(
        item["supervisor_error_type"] == "RuntimeError"
        and item["supervisor_processed"] == 0
        for item in body["departments"]
    )
    assert "sensitive database connection string" not in response.text
    assert supervisor.stop(timeout_seconds=2) is True
