from fastapi.testclient import TestClient

from akhand_arth.api import Settings, create_app
from akhand_arth.live_readiness import REQUIRED_GATES


TOKEN = "r" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


def make_client(tmp_path, costs, clock):
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits={"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000},
        owner="readiness-test",
    )
    return TestClient(create_app(settings, TOKEN, tmp_path, clock=clock), headers=AUTH)


def test_live_readiness_api_fails_closed_by_default(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    response = client.post("/v1/live/readiness", json={"broker_name": "Dhan"})
    assert response.status_code == 200
    result = response.json()
    assert result["ready"] is False
    assert result["mode"] == "disabled"
    assert result["live_order_submission_available"] is False
    assert set(result["missing_gates"]) == set(REQUIRED_GATES)


def test_live_readiness_api_never_enables_live_orders_even_with_all_evidence(
    tmp_path, costs, clock
):
    client = make_client(tmp_path, costs, clock)
    response = client.post(
        "/v1/live/readiness",
        json={"broker_name": "Dhan", "gates": {name: True for name in REQUIRED_GATES}},
    )
    assert response.status_code == 200
    result = response.json()
    assert result["ready"] is True
    assert result["mode"] == "disabled"
    assert result["live_order_submission_available"] is False
    assert "not implemented" in result["reason"]


def test_live_readiness_api_requires_application_auth(tmp_path, costs, clock):
    client = make_client(tmp_path, costs, clock)
    response = client.post(
        "/v1/live/readiness",
        json={"broker_name": "Dhan"},
        headers={"Authorization": "Bearer wrong"},
    )
    assert response.status_code == 401
