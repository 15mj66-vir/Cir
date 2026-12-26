from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from fastapi.testclient import TestClient

from akhand_arth.api import Settings, create_app

TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def start(tmp_path, costs, clock):
    def build():
        limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
        settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
        return TestClient(create_app(settings, TOKEN, tmp_path, clock=clock), headers=AUTH)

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
    for route in client.app.routes:
        if route.path.startswith("/v1"):
            url = route.path.replace("{proposal_id}", "x")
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
    clock.now += timedelta(seconds=1)
    quote(client, clock)
    again = start()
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


def test_kill_blocks_and_resume_allows(client, clock):
    quote(client, clock)
    client.post("/v1/paper/kill", json={"reason": "test"})
    assert "kill switch" in decide(client, propose(client).json()).json()["detail"]
    client.post("/v1/paper/resume")
    assert decide(client, propose(client, "p2").json()).status_code == 200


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


def test_historical_evidence_dashboard_is_authenticated_and_read_only(client):
    denied = client.get(
        "/v1/research/historical-data/evidence",
        headers={"Authorization": "Bearer wrong"},
    )
    assert denied.status_code == 401

    response = client.get("/v1/research/historical-data/evidence?limit=10")
    assert response.status_code == 200
    payload = response.json()
    assert payload["dashboard"]["total_certifications"] == 0
    assert payload["audit_chain"]["status"] == "verified"
    assert payload["data_scope"] == "historical_research_certification"
    assert payload["live_trading_enabled"] is False
    assert payload["broker_orders_enabled"] is False


def test_historical_evidence_dashboard_rejects_invalid_limit(client):
    assert client.get(
        "/v1/research/historical-data/evidence?limit=0"
    ).status_code == 422


def test_portfolio_authorization_api_is_authenticated_and_fail_closed(start, tmp_path):
    client = start()
    payload = {"evidence_id": "not-registered", "dataset_sha256": "a" * 64}
    assert client.post(
        "/v1/research/portfolio/authorize-data",
        json=payload,
        headers={"Authorization": "Bearer wrong"},
    ).status_code == 401
    assert client.post(
        "/v1/research/portfolio/authorize-data",
        json=payload | {"dataset_sha256": "bad"},
    ).status_code == 422

    registry = CertificationEvidenceRegistry(tmp_path / "historical_evidence.db")
    registry.record({
        "certification_id": "blocked-cert",
        "status": "blocked",
        "reason": "test blocked",
        "research_only": True,
        "live_trading_enabled": False,
    })
    response = client.post(
        "/v1/research/portfolio/authorize-data",
        json=payload | {"evidence_id": "blocked-cert"},
    )
    assert response.status_code == 409
    assert response.json()["detail"]["authorized"] is False
    assert response.json()["detail"]["broker_orders_enabled"] is False
