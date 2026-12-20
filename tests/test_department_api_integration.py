from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from akhand_arth.api import Settings, create_app
from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.department_auth import (
    DepartmentAuthorizer,
    DepartmentPermission,
    DepartmentWorkerCredential,
)
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue


def worker_auth(token):
    return {"Authorization": f"Bearer {token}"}


def test_engine_api_can_opt_in_to_department_router(tmp_path, costs):
    owner_token = "o" * 40
    worker_token = "w" * 40
    permissions = frozenset(DepartmentPermission)
    authorizer = DepartmentAuthorizer(
        [
            DepartmentWorkerCredential(
                worker_id="market-worker",
                token=worker_token,
                departments=frozenset({"market-intelligence"}),
                permissions=permissions,
            )
        ]
    )
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000},
        owner="owner",
    )
    app = create_app(
        settings, owner_token, tmp_path, department_authorizer=authorizer
    )
    client = TestClient(app)
    now = datetime.now(UTC)
    task = DepartmentTaskEnvelope(
        task_id="integrated-task",
        department_id="market-intelligence",
        correlation_id="corr-integrated",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
        payload={"instrument": "NIFTY"},
    )
    response = client.post(
        "/v1/departments/market-intelligence/tasks",
        headers=worker_auth(worker_token),
        json=task.model_dump(mode="json"),
    )
    assert response.status_code == 202
    assert client.get("/v1/paper/state", headers=worker_auth(owner_token)).status_code == 200
    assert (tmp_path / "department_tasks.sqlite").exists()


def test_engine_api_rejects_queue_without_authorizer(tmp_path, costs):
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000},
        owner="owner",
    )
    with pytest.raises(ValueError, match="requires department_authorizer"):
        create_app(
            settings,
            "o" * 40,
            tmp_path,
            department_queue=SQLiteTaskQueue(tmp_path / "tasks.sqlite"),
        )
