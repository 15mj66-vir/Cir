from datetime import UTC, datetime, timedelta

from fastapi.testclient import TestClient

from akhand_arth.api import Settings, create_app

OWNER_TOKEN = "o" * 40
AUTH = {"Authorization": f"Bearer {OWNER_TOKEN}"}


def settings(costs):
    return Settings(
        capital=2_000_000,
        costs=costs,
        limits={
            "max_open_risk": 20_000,
            "max_open_trades": 2,
            "max_daily_loss": 10_000,
        },
        owner="owner",
    )


def research_payload(now):
    bars = []
    for index in range(25):
        close = 100 + index
        bars.append(
            {
                "timestamp": (now - timedelta(minutes=24 - index)).isoformat(),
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


def test_research_api_requires_owner_token(tmp_path, costs):
    client = TestClient(create_app(settings(costs), OWNER_TOKEN, tmp_path))
    response = client.post(
        "/v1/research/runs",
        json=research_payload(datetime.now(UTC)),
    )
    assert response.status_code == 401
    assert client.post(
        "/v1/research/worker/cycle",
        headers={"Authorization": "Bearer wrong"},
        json={},
    ).status_code == 401


def test_research_api_runs_three_departments_and_persists_evidence(tmp_path, costs):
    client = TestClient(create_app(settings(costs), OWNER_TOKEN, tmp_path))
    payload = research_payload(datetime.now(UTC))

    accepted = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert accepted.status_code == 202
    assert accepted.json()["accepted"] is True
    assert accepted.json()["paper_only"] is True
    assert accepted.json()["execution_authorized"] is False

    processed = client.post(
        "/v1/research/worker/cycle",
        headers=AUTH,
        json={"max_tasks_per_department": 1},
    )
    assert processed.status_code == 200
    departments = processed.json()["departments"]
    assert [departments[name][0]["state"] for name in (
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    )] == ["succeeded", "succeeded", "succeeded"]

    result = client.get(
        "/v1/research/runs/api-correlation-1",
        headers=AUTH,
    )
    assert result.status_code == 200
    body = result.json()
    assert body["complete"] is True
    assert [item["department_id"] for item in body["artifacts"]] == [
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    ]
    assert body["artifacts"][2]["payload"]["requires_human_yes_no"] is True
    assert body["artifacts"][2]["payload"]["paper_only"] is True
    assert client.get("/v1/paper/state", headers=AUTH).json()["orders"] == []
    assert (tmp_path / "research_tasks.sqlite").exists()
    assert not (tmp_path / "department_tasks.sqlite").exists()


def test_research_api_rejects_undeclared_market_source(tmp_path, costs):
    client = TestClient(create_app(settings(costs), OWNER_TOKEN, tmp_path))
    payload = research_payload(datetime.now(UTC))
    payload["source_refs"] = ["feed:another-source"]

    response = client.post("/v1/research/runs", headers=AUTH, json=payload)
    assert response.status_code == 422
    assert "must be declared" in response.json()["detail"]
