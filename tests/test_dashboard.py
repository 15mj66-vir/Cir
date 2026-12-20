"""Dashboard serving and cookie-session security."""

import pytest
from fastapi.testclient import TestClient

from akhand_arth.api import CSRF_HEADER, SESSION_COOKIE, Settings, create_app

TOKEN = "d" * 32
LIMITS = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}


@pytest.fixture
def web(tmp_path, costs, clock):
    settings = Settings(capital=2_000_000, costs=costs, limits=LIMITS, owner="owner")
    return TestClient(create_app(settings, TOKEN, tmp_path, clock=clock))


def login(web):
    response = web.post("/v1/session", json={"token": TOKEN})
    assert response.status_code == 200, response.text
    return response


def test_dashboard_page_and_assets_are_served_with_strict_headers(web):
    page = web.get("/")
    assert page.status_code == 200
    assert "अखंड अर्थ परम" in page.text
    policy = page.headers["content-security-policy"]
    assert "script-src 'self'" in policy and "frame-ancestors 'none'" in policy
    assert page.headers["x-content-type-options"] == "nosniff"
    for asset in ("app.js", "app.css"):
        assert web.get(f"/app/{asset}").status_code == 200


def test_unknown_or_traversal_asset_is_not_served(web):
    assert web.get("/app/settings.json").status_code == 404
    assert web.get("/app/..%2Fapi.py").status_code == 404


def test_wrong_token_does_not_open_a_session(web):
    response = web.post("/v1/session", json={"token": "x" * 32})
    assert response.status_code == 401
    assert SESSION_COOKIE not in response.cookies
    assert web.get("/v1/paper/state").status_code == 401


def test_session_cookie_is_httponly_strict_and_not_the_raw_token(web):
    response = login(web)
    header = response.headers["set-cookie"]
    assert "HttpOnly" in header
    assert "SameSite=strict" in header or "samesite=strict" in header.lower()
    assert TOKEN not in header


def test_cookie_session_reads_state(web):
    login(web)
    state = web.get("/v1/paper/state")
    assert state.status_code == 200
    assert state.json()["mode"] == "paper"
    assert web.get("/v1/session").json()["owner"] == "owner"


def test_cookie_session_mutation_requires_dashboard_header(web):
    login(web)
    blocked = web.post("/v1/paper/kill", json={"reason": "csrf attempt"})
    assert blocked.status_code == 403
    assert web.get("/v1/paper/state").json()["killed"] is False

    allowed = web.post("/v1/paper/kill", json={"reason": "operator"}, headers={CSRF_HEADER: "1"})
    assert allowed.status_code == 200
    assert web.get("/v1/paper/state").json()["killed"] is True


def test_forged_cookie_is_rejected(web):
    web.cookies.set(SESSION_COOKIE, "0" * 64)
    assert web.get("/v1/paper/state").status_code == 401


def test_closing_the_session_removes_access(web):
    login(web)
    assert web.post("/v1/session/close").status_code == 200
    assert web.get("/v1/paper/state").status_code == 401


def test_bearer_token_still_works_without_dashboard_header(web):
    response = web.post(
        "/v1/paper/kill",
        json={"reason": "server-side caller"},
        headers={"Authorization": f"Bearer {TOKEN}"},
    )
    assert response.status_code == 200


def _manual_quote(clock, **meta):
    now = clock.now.isoformat()
    return {
        "quote": {
            "metadata": {
                "instrument_id": "NIFTY-FUT",
                "venue": "NSE",
                "source_id": "dashboard-manual",
                "sequence_id": 1,
                "event_time": now,
                "received_at": now,
                "provenance": "synthetic",
                "entitled": False,
                **meta,
            },
            "bid_price": 24000,
            "bid_quantity": 100,
            "ask_price": 24001,
            "ask_quantity": 100,
        }
    }


def practice_client(tmp_path, costs, clock, practice):
    settings = Settings(
        capital=2_000_000,
        costs=costs,
        limits=LIMITS,
        owner="owner",
        allow_provenance=frozenset({"exchange", "vendor", "synthetic"}),
        practice_mode=practice,
    )
    return TestClient(
        create_app(settings, TOKEN, tmp_path, clock=clock),
        headers={"Authorization": f"Bearer {TOKEN}"},
    )


def test_practice_mode_accepts_hand_entered_synthetic_quotes(tmp_path, costs, clock):
    client = practice_client(tmp_path, costs, clock, practice=True)
    assert client.post("/v1/paper/quotes", json=_manual_quote(clock)).status_code == 200
    assert client.get("/v1/paper/state").json()["practice_mode"] is True


def test_without_practice_mode_unlicensed_quotes_are_rejected(tmp_path, costs, clock):
    client = practice_client(tmp_path, costs, clock, practice=False)
    response = client.post("/v1/paper/quotes", json=_manual_quote(clock))
    assert response.status_code == 409
    assert "entitlement" in response.json()["detail"]


def test_practice_mode_never_waives_licence_for_exchange_data(tmp_path, costs, clock):
    client = practice_client(tmp_path, costs, clock, practice=True)
    response = client.post("/v1/paper/quotes", json=_manual_quote(clock, provenance="exchange"))
    assert response.status_code == 409
    assert "entitlement" in response.json()["detail"]


def test_practice_mode_requires_synthetic_provenance(costs):
    with pytest.raises(ValueError, match="practice_mode"):
        Settings(capital=1_000_000, costs=costs, limits=LIMITS, owner="o", practice_mode=True)
