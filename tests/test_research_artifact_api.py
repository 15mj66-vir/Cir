from datetime import UTC, datetime

from fastapi import FastAPI
from fastapi.testclient import TestClient

from akhand_arth.department_auth import (
    DepartmentAuthorizer,
    DepartmentPermission,
    DepartmentWorkerCredential,
)
from akhand_arth.research_artifact_api import create_research_artifact_router
from akhand_arth.research_artifacts import ResearchArtifact, ResearchArtifactStore


TOKEN = "r" * 40
MARKET = "market-intelligence"
QUANT = "quant-research"


def make_artifact(artifact_id, department_id, *, correlation_id="corr-read"):
    return ResearchArtifact(
        artifact_id=artifact_id,
        correlation_id=correlation_id,
        department_id=department_id,
        source_refs=["feed:test:read-api"],
        created_at=datetime.now(UTC),
        payload={"stance": "neutral", "summary": f"finding from {department_id}"},
    )


def make_client(tmp_path):
    store = ResearchArtifactStore(tmp_path / "artifacts.sqlite")
    store.put(make_artifact("market-1", MARKET))
    store.put(make_artifact("quant-1", QUANT))
    credential = DepartmentWorkerCredential(
        worker_id="market-reader",
        token=TOKEN,
        departments=frozenset({MARKET}),
        permissions=frozenset({DepartmentPermission.READ}),
    )
    app = FastAPI()
    app.include_router(
        create_research_artifact_router(store, DepartmentAuthorizer([credential]))
    )
    return TestClient(app), store


def auth(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def test_artifact_api_reads_only_own_department_artifact(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(
        f"/v1/departments/{MARKET}/artifacts/market-1", headers=auth()
    )
    assert response.status_code == 200
    assert response.json()["artifact_id"] == "market-1"
    assert response.json()["payload"]["stance"] == "neutral"


def test_artifact_api_hides_cross_department_artifact_as_not_found(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(
        f"/v1/departments/{MARKET}/artifacts/quant-1", headers=auth()
    )
    assert response.status_code == 404


def test_artifact_api_requires_read_permission_for_department(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(
        f"/v1/departments/{QUANT}/artifacts/quant-1", headers=auth()
    )
    assert response.status_code == 403


def test_artifact_api_requires_bearer_token(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(f"/v1/departments/{MARKET}/artifacts/market-1")
    assert response.status_code == 401


def test_artifact_api_lists_only_artifacts_in_authorized_department(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(
        f"/v1/departments/{MARKET}/correlations/corr-read/artifacts",
        headers=auth(),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["correlation_id"] == "corr-read"
    assert body["department_id"] == MARKET
    assert [item["artifact_id"] for item in body["artifacts"]] == ["market-1"]


def test_artifact_api_rejects_invalid_bearer_token(tmp_path):
    client, _ = make_client(tmp_path)
    response = client.get(
        f"/v1/departments/{MARKET}/artifacts/market-1",
        headers=auth("x" * 40),
    )
    assert response.status_code == 403
