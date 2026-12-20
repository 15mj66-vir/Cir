import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from akhand_arth.agents import initial_cohort
from akhand_arth.api import Settings, create_app
from akhand_arth.department_credentials import WorkloadCredentialManager
from akhand_arth.department_router import DepartmentRouter
from akhand_arth.department_task_store import SqliteDepartmentTaskStore
from akhand_arth.department_worker import DepartmentTaskWorker
from akhand_arth.orchestration import AdvisoryOrchestrator

TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}
WORKER_KEY = b"w" * 32
WORKER_CREDENTIALS = WorkloadCredentialManager({"test-worker-key": WORKER_KEY}, "test-worker-key")
WORKER_AUTH = {"Authorization": f"Bearer {WORKER_CREDENTIALS.issue('department-worker')}"}


@pytest.fixture
def start(tmp_path, costs, clock):
    def build():
        limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
        settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
        return TestClient(
            create_app(
                settings,
                TOKEN,
                tmp_path,
                clock=clock,
                department_workload_credentials=WORKER_CREDENTIALS,
            ),
            headers=AUTH,
        )

    return build


@pytest.fixture
def client(start):
    return start()


def quote(client, clock, bid=99.9, ask=100, size=1e6, **meta):
    at = clock.now.isoformat()
    metadata = {
        "instrument_id": "X",
        "venue": "NSE",
        "source_id": "s",
        "sequence_id": 1,
        "event_time": at,
        "received_at": at,
        "provenance": "vendor",
        "entitled": True,
    }
    return client.post(
        "/v1/paper/quotes",
        json={
            "quote": {
                "metadata": metadata | meta,
                "bid_price": bid,
                "ask_price": ask,
                "bid_quantity": size,
                "ask_quantity": size,
            }
        },
    )


def propose(client, pid="p1", **changes):
    body = {
        "proposal_id": pid,
        "instrument": "X",
        "side": "buy",
        "entry_price": 100,
        "stop_price": 95,
        "lot_size": 50,
        "strategy": "s",
        "strategy_version": "1",
    }
    return client.post("/v1/paper/proposals", json=body | changes)


def decide(client, made, decision="yes", **changes):
    body = {"proposal_hash": made["proposal_hash"], "decision": decision} | changes
    return client.post(f"/v1/paper/proposals/{made['proposal']['proposal_id']}/decision", json=body)


def test_token_is_required_everywhere_but_health(client):
    assert client.get("/health").json()["mode"] == "paper"
    login = client.post("/v1/session", json={"token": "wrong-token-of-enough-length-xx"})
    assert login.status_code == 401
    for route in client.app.routes:
        if route.path.startswith("/v1") and route.path not in {"/v1/session", "/v1/session/close"}:
            url = route.path.replace("{proposal_id}", "x").replace("{task_id}", "x")
            for headers in ({"Authorization": ""}, {"Authorization": "Bearer wrong"}):
                reply = client.request(next(iter(route.methods)), url, headers=headers, json={})
                assert reply.status_code == 401, route.path


def test_short_token_is_refused(tmp_path, costs):
    limits = {"max_open_risk": 1, "max_open_trades": 1, "max_daily_loss": 1}
    with pytest.raises(ValueError):
        create_app(Settings(capital=1, costs=costs, limits=limits, owner="o"), "short", tmp_path)


def test_full_paper_trade_survives_restart(start, clock):
    client = start()
    made = propose(client).json()
    assert made["proposal"]["estimated_loss"] <= made["max_planned_loss"] == 10_000
    assert quote(client, clock).status_code == 200
    assert decide(client, made).json()["state"] == "open"
    submitted = client.get("/v1/reconciliation/orders/p1")
    assert submitted.status_code == 200
    assert submitted.json()["status"] == "acknowledged"
    clock.now += timedelta(seconds=1)
    quote(client, clock)
    filled = client.get("/v1/reconciliation/orders/p1")
    assert filled.status_code == 200
    assert filled.json()["status"] == "filled"
    again = start()
    recovered = again.get("/v1/reconciliation/orders/p1")
    assert recovered.status_code == 200
    assert recovered.json()["status"] == "filled"
    position = again.get("/v1/paper/state").json()["positions"][0]
    assert position["units"] == made["units"] and position["stop"] == 95
    assert again.post("/v1/paper/positions/p1/close", json={}).status_code == 409  # no quote yet
    clock.now += timedelta(seconds=1)
    quote(again, clock, 104.9, 105)
    assert again.post("/v1/paper/positions/p1/close", json={}).json()["net_pnl"] > 0
    assert again.get("/v1/paper/state").json()["audit_intact"]


def test_yes_needs_the_exact_hash_and_a_fresh_quote(client, clock):
    made = propose(client).json()
    assert decide(client, made, proposal_hash="0" * 64).status_code == 409
    assert "no market data" in decide(client, made).json()["detail"]
    made = propose(client, "p2").json()
    quote(client, clock)
    clock.now += timedelta(seconds=10)
    assert "stale" in decide(client, made).json()["detail"]


def test_no_and_second_decision(client, clock):
    quote(client, clock)
    made = propose(client).json()
    assert decide(client, made, "no").json() == {"state": "rejected"}
    assert decide(client, made).status_code == 404
    assert client.get("/v1/paper/state").json()["orders"] == []


def test_double_tap_creates_one_order(client, clock):
    quote(client, clock)
    made = propose(client).json()
    with ThreadPoolExecutor(8) as pool:
        codes = list(pool.map(lambda _: decide(client, made).status_code, range(8)))
    assert sorted(codes) == [200] + [404] * 7
    assert len(client.get("/v1/paper/state").json()["orders"]) == 1


@pytest.mark.parametrize("meta", [{"entitled": False}, {"provenance": "synthetic"}])
def test_bad_quotes_are_refused(client, clock, meta):
    assert quote(client, clock, **meta).status_code == 409


def test_caller_cannot_set_size_or_wrong_stop(client):
    assert propose(client, lots=5000).status_code == 422
    assert propose(client, stop_price=105).status_code == 409
    assert propose(client, lot_size=100_000).status_code == 409


def test_kill_blocks_and_resume_allows_same_pending_proposal(client, clock):
    quote(client, clock)
    client.post("/v1/paper/kill", json={"reason": "test"})
    made = propose(client).json()
    blocked = decide(client, made)
    assert blocked.status_code == 409
    assert "kill switch" in blocked.json()["detail"]
    client.post("/v1/paper/resume")
    assert decide(client, made).status_code == 200


def test_kill_cancels_working_entries_but_preserves_existing_positions(client, clock):
    # Establish a filled X position.
    assert quote(client, clock).status_code == 200
    first = propose(client, "filled-x").json()
    assert decide(client, first).status_code == 200
    clock.now += timedelta(seconds=1)
    assert quote(client, clock, bid=99.9, ask=100, sequence_id=2).status_code == 200
    before = client.get("/v1/paper/state").json()
    assert [item["id"] for item in before["positions"]] == ["filled-x"]

    # Establish a separate, approved but still-working Y entry.
    clock.now += timedelta(seconds=1)
    assert quote(client, clock, instrument_id="Y", sequence_id=1).status_code == 200
    second = propose(client, "working-y", instrument="Y").json()
    assert decide(client, second).status_code == 200
    pending = client.get("/v1/paper/state").json()
    assert {item["id"]: item["state"] for item in pending["orders"]} == {
        "filled-x": "filled",
        "working-y": "open",
    }

    stopped = client.post("/v1/paper/kill", json={"reason": "operator test"})
    assert stopped.status_code == 200
    after = client.get("/v1/paper/state").json()
    assert after["killed"] is True
    assert {item["id"]: item["state"] for item in after["orders"]} == {
        "filled-x": "filled",
        "working-y": "cancelled",
    }
    assert [item["id"] for item in after["positions"]] == ["filled-x"]


def test_paper_reconciliation_match_and_mismatch_fail_closed(client, clock):
    matched = client.post("/v1/paper/reconcile", json={"external_units": {}})
    assert matched.status_code == 200, matched.text
    assert matched.json() == {
        "matched": True,
        "mismatches": [],
        "killed": False,
        "paper_only": True,
        "snapshot_source": "caller_supplied",
        "broker_connection_verified": False,
    }

    # Create a filled paper position, then submit a conflicting external snapshot.
    assert quote(client, clock).status_code == 200
    made = propose(client, "reconcile-position").json()
    assert decide(client, made).status_code == 200
    clock.now += timedelta(seconds=1)
    assert quote(client, clock, sequence_id=2).status_code == 200
    before = client.get("/v1/paper/state").json()
    assert len(before["positions"]) == 1
    assert before["positions"][0]["units"] > 0

    mismatch = client.post("/v1/paper/reconcile", json={"external_units": {"X": 0}})
    assert mismatch.status_code == 200, mismatch.text
    body = mismatch.json()
    assert body["matched"] is False
    assert body["mismatches"] == ["X"]
    assert body["killed"] is True
    assert body["broker_connection_verified"] is False

    after = client.get("/v1/paper/state").json()
    assert after["killed"] is True
    # Reconciliation does not silently flatten or erase an open position.
    assert len(after["positions"]) == 1
    assert after["positions"][0]["id"] == "reconcile-position"


def test_paper_reconciliation_rejects_non_finite_units():
    from pydantic import ValidationError

    from akhand_arth.api import ReconcileIn

    with pytest.raises(ValidationError):
        ReconcileIn.model_validate({"external_units": {"X": float("nan")}})


def test_order_preview_requires_fresh_market_data(client):
    response = client.post(
        "/v1/order-preview",
        json={
            "preview_id": "preview-no-quote",
            "instrument": "X",
            "side": "buy",
            "entry_price": 100,
            "stop_price": 95,
            "lot_size": 50,
            "strategy": "breakout",
            "strategy_version": "v1",
        },
    )
    assert response.status_code == 409


def test_order_preview_returns_non_executable_risk_bounded_preview(client, clock, tmp_path):
    assert quote(client, clock).status_code == 200
    response = client.post(
        "/v1/order-preview",
        json={
            "preview_id": "preview-001",
            "instrument": "X",
            "side": "buy",
            "entry_price": 100,
            "stop_price": 95,
            "lot_size": 50,
            "strategy": "breakout",
            "strategy_version": "v1",
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["execution_mode"] == "preview_only"
    assert result["executable"] is False
    assert result["data_quality_verified"] is True
    assert result["estimated_loss"] <= result["max_planned_loss"] == 10_000
    assert result["lots"] > 0
    assert len(result["preview_hash"]) == 64
    audit_text = (tmp_path / "audit.jsonl").read_text()
    assert "order_preview_created" in audit_text


def test_order_preview_requires_authentication(client):
    response = client.post(
        "/v1/order-preview",
        json={
            "preview_id": "p",
            "instrument": "X",
            "side": "buy",
            "entry_price": 100,
            "stop_price": 95,
            "lot_size": 50,
            "strategy": "s",
            "strategy_version": "1",
        },
        headers={"Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401


def make_order_preview(client, clock, preview_id="approval-preview"):
    assert quote(client, clock).status_code == 200
    response = client.post(
        "/v1/order-preview",
        json={
            "preview_id": preview_id,
            "instrument": "X",
            "side": "buy",
            "entry_price": 100,
            "stop_price": 95,
            "lot_size": 50,
            "strategy": "breakout",
            "strategy_version": "v1",
        },
    )
    assert response.status_code == 200
    return response.json()


def test_preview_approval_requires_exact_hash_and_never_executes(client, clock):
    preview = make_order_preview(client, clock)
    wrong = client.post(
        f"/v1/order-preview/{preview['preview_id']}/approval",
        json={"preview_hash": "0" * 64, "decision": "yes"},
    )
    assert wrong.status_code == 409

    approved = client.post(
        f"/v1/order-preview/{preview['preview_id']}/approval",
        json={"preview_hash": preview["preview_hash"], "decision": "yes"},
    )
    assert approved.status_code == 200
    result = approved.json()
    assert result["approval_bound"] is True
    assert result["decision"] == "yes"
    assert result["execution_performed"] is False
    assert result["execution_mode"] == "preview_only"
    assert client.get("/v1/paper/state").json()["orders"] == []
    assert client.get("/v1/paper/state").json()["positions"] == []


def test_preview_approval_is_one_time_and_no_is_recorded(client, clock):
    preview = make_order_preview(client, clock, "preview-no")
    path = f"/v1/order-preview/{preview['preview_id']}/approval"
    payload = {"preview_hash": preview["preview_hash"], "decision": "no"}
    response = client.post(path, json=payload)
    assert response.status_code == 200
    assert response.json()["decision"] == "no"
    assert client.post(path, json=payload).status_code == 409
    assert client.get("/v1/paper/state").json()["orders"] == []


def test_preview_approval_rejects_expired_preview(client, clock):
    preview = make_order_preview(client, clock, "preview-expired")
    clock.now += timedelta(minutes=2)
    response = client.post(
        f"/v1/order-preview/{preview['preview_id']}/approval",
        json={"preview_hash": preview["preview_hash"], "decision": "yes"},
    )
    assert response.status_code == 409
    assert "expired" in response.text


def test_preview_and_approval_survive_api_restart(start, client, clock):
    preview = make_order_preview(client, clock, "durable-preview")
    restarted_client = start()
    response = restarted_client.post(
        f"/v1/order-preview/{preview['preview_id']}/approval",
        json={"preview_hash": preview["preview_hash"], "decision": "yes"},
    )
    assert response.status_code == 200
    assert response.json()["decision"] == "yes"
    replay = restarted_client.post(
        f"/v1/order-preview/{preview['preview_id']}/approval",
        json={"preview_hash": preview["preview_hash"], "decision": "yes"},
    )
    assert replay.status_code == 409


def test_duplicate_preview_id_is_rejected(client, clock):
    make_order_preview(client, clock, "duplicate-preview")
    quote(client, clock, sequence_id=2)
    response = client.post(
        "/v1/order-preview",
        json={
            "preview_id": "duplicate-preview",
            "instrument": "X",
            "side": "buy",
            "entry_price": 100,
            "stop_price": 95,
            "lot_size": 50,
            "strategy": "breakout",
            "strategy_version": "v1",
        },
    )
    assert response.status_code == 409


def test_preview_approval_rejects_unknown_preview(client):
    response = client.post(
        "/v1/order-preview/not-created/approval",
        json={"preview_hash": "a" * 64, "decision": "yes"},
    )
    assert response.status_code == 404


def test_reconciliation_api_persists_broker_observations(client, start):
    registered = client.post(
        "/v1/reconciliation/orders",
        json={
            "client_order_id": "paper-link-001",
            "requested_units": 100,
            "status": "submit_pending",
        },
    )
    assert registered.status_code == 200
    event = {
        "event_id": "broker-event-001",
        "broker_order_id": "broker-order-001",
        "status": "partially_filled",
        "cumulative_filled_units": 40,
        "average_fill_price": 100.5,
        "event_at": "2026-01-05T05:00:01+00:00",
    }
    applied = client.post("/v1/reconciliation/orders/paper-link-001/events", json=event)
    assert applied.status_code == 200
    assert applied.json()["record"]["cumulative_filled_units"] == 40
    duplicate = client.post("/v1/reconciliation/orders/paper-link-001/events", json=event)
    assert duplicate.status_code == 200
    assert duplicate.json()["duplicate"] is True

    restarted = start()
    state = restarted.get("/v1/reconciliation/orders/paper-link-001")
    assert state.status_code == 200
    assert state.json()["status"] == "partially_filled"
    assert state.json()["cumulative_filled_units"] == 40


def test_reconciliation_api_rejects_unregistered_order_and_bad_fill(client):
    event = {
        "event_id": "unknown-event",
        "broker_order_id": "broker-order-001",
        "status": "acknowledged",
        "cumulative_filled_units": 0,
        "average_fill_price": 0,
        "event_at": "2026-01-05T05:00:01+00:00",
    }
    assert client.post("/v1/reconciliation/orders/missing/events", json=event).status_code == 404
    bad = client.post(
        "/v1/reconciliation/orders",
        json={
            "client_order_id": "bad-order",
            "requested_units": 100,
            "status": "filled",
            "cumulative_filled_units": 50,
            "average_fill_price": 100,
        },
    )
    assert bad.status_code == 422


def test_reconciliation_api_rejects_event_id_reuse_across_orders(client):
    for order_id in ("client-A", "client-B"):
        response = client.post(
            "/v1/reconciliation/orders",
            json={"client_order_id": order_id, "requested_units": 100},
        )
        assert response.status_code == 200

    event = {
        "event_id": "globally-unique-event",
        "broker_order_id": "broker-A",
        "status": "acknowledged",
        "cumulative_filled_units": 0,
        "average_fill_price": 0,
        "event_at": "2026-01-05T05:00:01+00:00",
    }
    accepted = client.post("/v1/reconciliation/orders/client-A/events", json=event)
    assert accepted.status_code == 200
    rejected = client.post("/v1/reconciliation/orders/client-B/events", json=event)
    assert rejected.status_code == 409
    state = client.get("/v1/reconciliation/orders/client-B")
    assert state.status_code == 200
    assert state.json()["status"] == "submit_pending"


def test_reconciliation_api_requires_authentication(client):
    response = client.post(
        "/v1/reconciliation/orders",
        json={"client_order_id": "unauth", "requested_units": 100},
        headers={"Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401


def test_calculators(client):
    body = {"kind": "call", "spot": 42, "strike": 40, "years": 0.5, "rate": 0.1, "vol": 0.2}
    assert client.post("/v1/options/greeks", json=body).json()["price"] == pytest.approx(
        4.76, abs=0.01
    )
    leg = {"kind": "call", "side": "buy", "price": 5, "strike": 100, "units": 1}
    assert client.post("/v1/options/payoff", json={"legs": [leg]}).json()["breakevens"] == [105]
    assert (
        client.post("/v1/options/payoff", json={"legs": [leg | {"strike": 0}]}).status_code == 422
    )
    body = {"capital": 2e6, "entry_price": 100, "stop_price": 95}
    assert client.post("/v1/risk", json=body).json()["allowed"] is False
    assert client.post("/v1/risk", json=body | {"risk_fraction": 0.02}).status_code == 422


def test_missing_market_data_does_not_consume_yes_proposal(client, clock):
    made = propose(client, "retry-after-data").json()
    blocked = decide(client, made)
    assert blocked.status_code == 409
    assert "no market data" in blocked.json()["detail"]
    assert client.get("/v1/paper/state").json()["orders"] == []

    assert quote(client, clock).status_code == 200
    retried = decide(client, made)
    assert retried.status_code == 200
    assert retried.json()["state"] == "open"
    assert len(client.get("/v1/paper/state").json()["orders"]) == 1


def test_expired_pending_proposal_is_consumed_and_cannot_be_retried(client, clock):
    made = propose(client, "expired-pending").json()
    clock.now += timedelta(minutes=6)
    expired = decide(client, made)
    assert expired.status_code == 404
    assert "expired" in expired.json()["detail"]
    assert decide(client, made).status_code == 404


def department_task(clock, task_id="research-001", **changes):
    body = {
        "department_id": "core-research",
        "task_id": task_id,
        "correlation_id": f"corr-{task_id}",
        "schema_version": "1.0",
        "source_refs": ["test:fixture"],
        "created_at": clock.now.isoformat(),
        "expires_at": (clock.now + timedelta(minutes=2)).isoformat(),
        "status": "queued",
        "payload": {
            "objective": "Assess current NIFTY market regime",
            "instrument": "NIFTY",
            "context": {},
        },
    }
    return body | changes


def test_department_readiness_uses_shared_worker_heartbeat(tmp_path, costs, clock):
    limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
    settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
    client = TestClient(create_app(settings, TOKEN, tmp_path, clock=clock), headers=AUTH)
    store = SqliteDepartmentTaskStore(tmp_path / "department_tasks.db")
    router = DepartmentRouter(
        {"core-research": AdvisoryOrchestrator(initial_cohort())},
        clock=lambda: clock.now,
    )
    worker = DepartmentTaskWorker(store, router, worker_id="api-shared-worker")

    assert worker.run_once() is False
    report = client.get("/v1/departments/readiness").json()
    core = next(row for row in report["departments"] if row["department_id"] == "core-research")
    assert core["runtime_health"] == "healthy"
    assert core["tests_passed"] is False
    # Health alone is insufficient: data access scopes and validation evidence remain unverified.
    assert core["status"] == "permissions_pending"
    store.close()


def test_department_readiness_reports_all_enabled_departments_without_fake_health(client):
    response = client.get("/v1/departments/readiness")

    assert response.status_code == 200
    report = response.json()
    assert report["total_departments"] == 20
    assert report["enabled_departments"] == 20
    assert report["operational_departments"] == 0

    departments = {row["department_id"]: row for row in report["departments"]}
    assert departments["core-research"]["status"] == "permissions_pending"
    assert departments["core-research"]["orchestrator_registered"] is True
    assert departments["core-research"]["runtime_health"] == "unknown"
    assert departments["core-research"]["tests_passed"] is False
    assert sum(row["status"] == "implementation_pending" for row in departments.values()) == 15
    assert sum(row["orchestrator_registered"] for row in departments.values()) == 5


def test_department_task_api_requires_authentication(client):
    response = client.post(
        "/v1/departments/tasks",
        json={"task_id": "x"},
        headers={"Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401


def test_department_task_api_enqueue_is_idempotent_and_status_is_readable(client, clock):
    body = department_task(clock)
    first = client.post("/v1/departments/tasks", json=body)
    assert first.status_code == 200
    assert first.json()["accepted"] is True
    assert first.json()["duplicate"] is False

    second = client.post("/v1/departments/tasks", json=body)
    assert second.status_code == 200
    assert second.json()["duplicate"] is True

    status = client.get("/v1/departments/tasks/research-001")
    assert status.status_code == 200
    assert status.json()["status"] == "queued"
    assert status.json()["correlation_id"] == "corr-research-001"


def test_department_task_api_rejects_conflicting_task_id(client, clock):
    first = department_task(clock)
    assert client.post("/v1/departments/tasks", json=first).status_code == 200
    changed = department_task(
        clock,
        payload={
            "objective": "Different objective",
            "instrument": "NIFTY",
            "context": {},
        },
    )
    response = client.post("/v1/departments/tasks", json=changed)
    assert response.status_code == 409


def test_department_task_api_rejects_unregistered_department(client, clock):
    body = department_task(clock, department_id="options-research")
    response = client.post("/v1/departments/tasks", json=body)
    assert response.status_code == 422


def test_enabled_non_operational_department_task_stays_queued(client, clock):
    body = department_task(clock, department_id="options-intelligence", task_id="options-001")
    accepted = client.post("/v1/departments/tasks", json=body)
    assert accepted.status_code == 200
    assert accepted.json()["accepted"] is True

    dispatched = client.post("/v1/departments/dispatch-next", json={}, headers=WORKER_AUTH)
    assert dispatched.status_code == 200
    assert dispatched.json() == {"state": "idle"}
    status = client.get("/v1/departments/tasks/options-001")
    assert status.status_code == 200
    assert status.json()["status"] == "queued"


def test_department_task_api_dispatches_only_advisory_findings(client, clock, tmp_path):
    body = department_task(clock)
    assert client.post("/v1/departments/tasks", json=body).status_code == 200

    response = client.post("/v1/departments/dispatch-next", json={}, headers=WORKER_AUTH)
    assert response.status_code == 200
    result = response.json()
    assert result["state"] == "completed"
    dispatch = result["dispatch"]
    assert dispatch["task_id"] == "research-001"
    assert dispatch["correlation_id"] == "corr-research-001"
    assert dispatch["source_refs"] == ["test:fixture"]
    assert all(run["finding"]["advisory_only"] is True for run in dispatch["runs"])

    status = client.get("/v1/departments/tasks/research-001")
    assert status.json()["status"] == "completed"
    assert status.json()["result"]["task_id"] == "research-001"
    audit_text = (tmp_path / "audit.jsonl").read_text()
    audit_entries = [json.loads(line) for line in audit_text.splitlines()]
    auth_event = next(item for item in audit_entries if item["action"] == "workload_auth_success")
    assert auth_event["actor"] == "department-worker"
    assert auth_event["detail"]["credential_id"]
    assert WORKER_AUTH["Authorization"].split(" ", 1)[1] not in audit_text
    repeated = client.post("/v1/departments/tasks", json=body)
    assert repeated.status_code == 200
    assert repeated.json()["duplicate"] is True
    assert repeated.json()["status"] == "completed"


def test_department_task_api_returns_idle_when_queue_is_empty(client):
    response = client.post("/v1/departments/dispatch-next", json={}, headers=WORKER_AUTH)
    assert response.status_code == 200
    assert response.json() == {"state": "idle"}


def test_department_task_api_rejects_already_expired_task(client, clock):
    body = department_task(
        clock,
        created_at=(clock.now - timedelta(minutes=1)).isoformat(),
        expires_at=(clock.now - timedelta(seconds=1)).isoformat(),
    )
    response = client.post("/v1/departments/tasks", json=body)
    assert response.status_code == 422


def test_department_task_api_status_returns_404_for_unknown_task(client):
    response = client.get("/v1/departments/tasks/missing")
    assert response.status_code == 404


def test_department_task_api_concurrent_enqueue_is_idempotent(client, clock):
    body = department_task(clock)
    with ThreadPoolExecutor(8) as pool:
        replies = list(
            pool.map(
                lambda _: client.post("/v1/departments/tasks", json=body).json(),
                range(8),
            )
        )
    assert sum(reply["duplicate"] is False for reply in replies) == 1
    assert sum(reply["duplicate"] is True for reply in replies) == 7
    assert client.get("/v1/departments/tasks/research-001").json()["status"] == "queued"


def market_intelligence_body(clock, *, direction=1, age_minutes=0):
    observed = clock.now
    start = observed - timedelta(minutes=20 + age_minutes)
    bars = []
    for index in range(21):
        close = 100 + direction * index
        at = start + timedelta(minutes=index)
        bars.append(
            {
                "time": at.isoformat(),
                "open": close - 0.2 * direction,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
                "volume": 1000 + index,
            }
        )
    return {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": "NSE",
        "timeframe": "1m",
        "observed_at": observed.isoformat(),
        "bars": bars,
        "breadth": {"advancers": 120, "decliners": 30, "unchanged": 10},
        "sector_relative_strength": [
            {"sector": "IT", "return_pct": 1.8},
            {"sector": "Auto", "return_pct": 2.1},
        ],
        "benchmark_return_pct": 0.7,
    }


def test_market_intelligence_api_returns_advisory_assessment(client, clock):
    response = client.post(
        "/v1/market-intelligence/assess",
        json=market_intelligence_body(clock),
    )
    assert response.status_code == 200
    result = response.json()
    assert result["regime"] == "trend_up"
    assert result["stance"] == "bullish"
    assert result["advisory_only"] is True
    assert result["leading_sectors"] == ["Auto", "IT"]
    assert "broker_order" not in result


def test_market_intelligence_api_abstains_on_stale_bars(client, clock):
    response = client.post(
        "/v1/market-intelligence/assess",
        json=market_intelligence_body(clock, age_minutes=60),
    )
    assert response.status_code == 200
    assert response.json()["stance"] == "abstain"
    assert response.json()["confidence"] == 0
    assert "stale bar data" in response.json()["warnings"]


def test_market_intelligence_api_rejects_future_bar(client, clock):
    body = market_intelligence_body(clock)
    body["bars"][-1]["time"] = (clock.now + timedelta(minutes=1)).isoformat()
    assert client.post("/v1/market-intelligence/assess", json=body).status_code == 422


def test_market_intelligence_api_rejects_unknown_order_fields(client, clock):
    body = market_intelligence_body(clock) | {"broker_order": {"side": "buy"}}
    assert client.post("/v1/market-intelligence/assess", json=body).status_code == 422


def technical_analysis_body(clock, *, age_minutes=0, breakout=False):
    observed = clock.now
    start = observed - timedelta(minutes=50 + age_minutes)
    bars = []
    for index in range(51):
        close = 100 + index
        if breakout and index == 50:
            close = 160
        at = start + timedelta(minutes=index)
        bars.append(
            {
                "time": at.isoformat(),
                "open": close - 0.2,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
                "volume": 2500 if breakout and index == 50 else 1000,
            }
        )
    return {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": "NSE",
        "timeframe": "1m",
        "observed_at": observed.isoformat(),
        "bars": bars,
    }


def test_technical_analysis_api_returns_completed_bar_features(client, clock):
    response = client.post(
        "/v1/technical-analysis/assess",
        json=technical_analysis_body(clock, breakout=True),
    )
    assert response.status_code == 200
    result = response.json()
    assert result["sma20"] > 0
    assert result["sma50"] > 0
    assert result["atr14"] > 0
    assert result["breakout_candidate"] == "up"
    assert result["volume_confirmed"] is True
    assert result["advisory_only"] is True


def test_technical_analysis_api_abstains_on_stale_data(client, clock):
    response = client.post(
        "/v1/technical-analysis/assess",
        json=technical_analysis_body(clock, age_minutes=60),
    )
    assert response.status_code == 200
    assert response.json()["stance"] == "abstain"
    assert "stale bar data" in response.json()["warnings"]


def test_technical_analysis_api_rejects_invalid_and_unknown_order_fields(client, clock):
    body = technical_analysis_body(clock)
    body["bars"][-1]["time"] = (clock.now + timedelta(minutes=1)).isoformat()
    assert client.post("/v1/technical-analysis/assess", json=body).status_code == 422
    body = technical_analysis_body(clock) | {"broker_order": {"side": "buy"}}
    assert client.post("/v1/technical-analysis/assess", json=body).status_code == 422


def fundamental_analysis_body():
    return {
        "issuer_id": "INE123",
        "symbol": "EXAMPLE",
        "currency": "INR",
        "data_as_of": "2025-03-31",
        "market_cap": 2000,
        "source_refs": ["annual-report:2025"],
        "periods": [
            {
                "period_end": "2024-03-31",
                "revenue": 800,
                "operating_income": 140,
                "net_income": 80,
                "total_assets": 1400,
                "total_equity": 850,
                "total_debt": 300,
                "current_assets": 450,
                "current_liabilities": 250,
                "operating_cash_flow": 100,
                "capital_expenditure": 35,
                "diluted_shares": 100,
            },
            {
                "period_end": "2025-03-31",
                "revenue": 1000,
                "operating_income": 180,
                "net_income": 100,
                "total_assets": 1500,
                "total_equity": 900,
                "total_debt": 300,
                "current_assets": 500,
                "current_liabilities": 250,
                "operating_cash_flow": 130,
                "capital_expenditure": 40,
                "diluted_shares": 100,
            },
        ],
    }


def test_fundamental_analysis_api_returns_financial_ratios(client):
    response = client.post(
        "/v1/fundamental-analysis/assess",
        json=fundamental_analysis_body(),
    )
    assert response.status_code == 200
    result = response.json()
    assert result["revenue_growth_pct"] == pytest.approx(25)
    assert result["operating_margin_pct"] == pytest.approx(18)
    assert result["free_cash_flow"] == pytest.approx(90)
    assert result["price_to_earnings"] == pytest.approx(20)
    assert result["advisory_only"] is True


def test_fundamental_analysis_api_rejects_unknown_order_fields(client):
    body = fundamental_analysis_body() | {"broker_order": {"side": "buy"}}
    assert client.post("/v1/fundamental-analysis/assess", json=body).status_code == 422


def test_quantitative_research_api_returns_risk_and_benchmark_statistics(client):
    response = client.post(
        "/v1/quantitative-research/assess",
        json={
            "instrument_id": "NSE:NIFTY",
            "prices": [100, 101, 99, 103, 102, 106, 104],
            "benchmark_prices": [200, 201, 200, 202, 201, 203, 204],
            "periods_per_year": 252,
            "annual_risk_free_rate": 0.05,
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["annualized_volatility_pct"] > 0
    assert result["maximum_drawdown_pct"] > 0
    assert result["benchmark_beta"] is not None
    assert result["advisory_only"] is True


def test_quantitative_research_api_rejects_unknown_order_fields(client):
    body = {
        "instrument_id": "NSE:NIFTY",
        "prices": [100, 101, 99],
        "broker_order": {"side": "buy"},
    }
    assert client.post("/v1/quantitative-research/assess", json=body).status_code == 422


def test_department_implementation_snapshot_reports_registered_vs_pending(client):
    response = client.get("/v1/departments/implementations")
    assert response.status_code == 200
    result = response.json()
    assert result["catalogue_count"] == 20
    assert result["orchestrator_registered_count"] == 5
    assert result["pending_implementation_count"] == 15
    assert result["operational_readiness_asserted"] is False
    assert result["departments"]["fundamental-analysis"]["orchestrator_registered"] is True
    assert result["departments"]["quantitative-research"]["agent_runner_count"] == 1


def test_department_worker_cannot_claim_another_registered_department(client, clock):
    body = department_task(
        clock,
        task_id="market-intelligence-001",
        department_id="market-intelligence",
    )
    accepted = client.post("/v1/departments/tasks", json=body)
    assert accepted.status_code == 200

    # The API worker principal is scoped to core-research only. Even though a
    # market-intelligence orchestrator is registered, its task must stay queued.
    dispatched = client.post("/v1/departments/dispatch-next", json={}, headers=WORKER_AUTH)
    assert dispatched.status_code == 200
    assert dispatched.json() == {"state": "idle"}
    status = client.get("/v1/departments/tasks/market-intelligence-001")
    assert status.status_code == 200
    assert status.json()["status"] == "queued"
    assert status.json()["attempts"] == 0


def test_department_dispatch_rejects_application_token(client):
    response = client.post("/v1/departments/dispatch-next", json={}, headers=AUTH)
    assert response.status_code == 401


def test_department_dispatch_rejects_wrong_workload_principal(client):
    token = WORKER_CREDENTIALS.issue("department-auditor")
    response = client.post(
        "/v1/departments/dispatch-next",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_department_dispatch_rejects_revoked_worker_credential(client, tmp_path):
    token = WORKER_CREDENTIALS.issue("department-worker")
    WORKER_CREDENTIALS.revoke(token)
    response = client.post(
        "/v1/departments/dispatch-next",
        json={},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 401
    entries = [json.loads(line) for line in (tmp_path / "audit.jsonl").read_text().splitlines()]
    denied = next(item for item in entries if item["action"] == "workload_auth_denied")
    assert denied["detail"]["reason"] == "credential_invalid_or_revoked"
    assert token not in (tmp_path / "audit.jsonl").read_text()
