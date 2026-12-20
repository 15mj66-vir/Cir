from datetime import UTC, datetime, timedelta

# ruff: noqa: I001 - mixed FastAPI/pytest imports retained for this test module.

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from akhand_arth.contracts import DepartmentTaskEnvelope
from akhand_arth.department_api import create_department_router
from akhand_arth.department_auth import (
    DepartmentAuthorizer,
    DepartmentPermission,
    DepartmentWorkerCredential,
)
from akhand_arth.sqlite_task_queue import SQLiteTaskQueue


TOKEN = "m" * 40
DEPARTMENT = "market-intelligence"
PERMISSIONS = frozenset(DepartmentPermission)


@pytest.fixture
def client(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "department.sqlite")
    authorizer = DepartmentAuthorizer(
        [
            DepartmentWorkerCredential(
                worker_id="market-worker",
                token=TOKEN,
                departments=frozenset({DEPARTMENT}),
                permissions=PERMISSIONS,
            )
        ]
    )
    app = FastAPI()
    app.include_router(create_department_router(queue, authorizer))
    return TestClient(app), queue


def envelope(task_id="task-1", department_id=DEPARTMENT):
    now = datetime.now(UTC)
    return DepartmentTaskEnvelope(
        task_id=task_id,
        department_id=department_id,
        correlation_id="corr-1",
        created_at=now,
        expires_at=now + timedelta(minutes=5),
        source_refs=["vendor:nse:seq:100"],
        payload={"instrument": "NIFTY", "timeframe": "5m"},
    )


def auth(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def test_department_api_requires_valid_worker_token(client):
    http, _ = client
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        json=envelope().model_dump(mode="json"),
    )
    assert response.status_code == 401, response.text
    denied = http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        headers=auth("x" * 40),
        json=envelope().model_dump(mode="json"),
    )
    assert denied.status_code == 403


def test_department_api_enqueues_and_claims_only_scoped_tasks(client):
    http, queue = client
    queue.enqueue(envelope("quant-task", "quant-research"))
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        headers=auth(),
        json=envelope().model_dump(mode="json"),
    )
    assert response.status_code == 202
    assert response.json()["created"] is True
    claimed = http.post(
        f"/v1/departments/{DEPARTMENT}/claim",
        headers=auth(),
        json={"lease_seconds": 30},
    )
    assert claimed.status_code == 200
    assert claimed.json()["task_id"] == "task-1"


def test_department_api_rejects_cross_department_enqueue(client):
    http, _ = client
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        headers=auth(),
        json=envelope(department_id="quant-research").model_dump(mode="json"),
    )
    assert response.status_code == 403


def test_department_api_reads_only_authorized_department(client):
    http, _ = client
    queue = client[1]
    queue.enqueue(envelope())
    assert http.get(
        "/v1/departments/quant-research/tasks/task-1", headers=auth()
    ).status_code == 403
    assert http.get(
        f"/v1/departments/{DEPARTMENT}/tasks/task-1", headers=auth()
    ).status_code == 200


def test_department_api_acknowledges_exact_lease(client):
    http, _ = client
    http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        headers=auth(),
        json=envelope().model_dump(mode="json"),
    )
    lease = http.post(
        f"/v1/departments/{DEPARTMENT}/claim",
        headers=auth(),
        json={"lease_seconds": 30},
    ).json()
    ack = http.post(
        f"/v1/departments/{DEPARTMENT}/acknowledge", headers=auth(), json=lease
    )
    assert ack.status_code == 200
    assert ack.json() == {"acknowledged": True}
    assert http.get(
        f"/v1/departments/{DEPARTMENT}/tasks/task-1", headers=auth()
    ).json()["status"] == "succeeded"


def test_department_api_rejects_stale_or_forged_lease(client):
    http, _ = client
    http.post(
        f"/v1/departments/{DEPARTMENT}/tasks",
        headers=auth(),
        json=envelope().model_dump(mode="json"),
    )
    lease = http.post(
        f"/v1/departments/{DEPARTMENT}/claim",
        headers=auth(),
        json={"lease_seconds": 30},
    ).json()
    lease["lease_token"] = "forged-lease-token-123456"
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/acknowledge", headers=auth(), json=lease
    )
    assert response.status_code == 409


def test_department_api_rejects_worker_without_ack_permission(tmp_path):
    queue = SQLiteTaskQueue(tmp_path / "department.sqlite")
    credential = DepartmentWorkerCredential(
        worker_id="read-only",
        token="r" * 40,
        departments=frozenset({DEPARTMENT}),
        permissions=frozenset({DepartmentPermission.READ}),
    )
    app = FastAPI()
    app.include_router(create_department_router(queue, DepartmentAuthorizer([credential])))
    http = TestClient(app)
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/claim",
        headers=auth("r" * 40),
        json={"lease_seconds": 30},
    )
    assert response.status_code == 403


def test_department_api_rejects_expired_task_enqueue(client):
    http, _ = client
    expired = envelope()
    data = expired.model_dump(mode="json")
    data["created_at"] = (datetime.now(UTC) - timedelta(minutes=2)).isoformat()
    data["expires_at"] = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    response = http.post(
        f"/v1/departments/{DEPARTMENT}/tasks", headers=auth(), json=data
    )
    assert response.status_code == 409
