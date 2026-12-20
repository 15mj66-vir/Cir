from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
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
    assert quote(
        client, clock, instrument_id="Y", sequence_id=1
    ).status_code == 200
    second = propose(
        client, "working-y", instrument="Y"
    ).json()
    assert decide(client, second).status_code == 200
    pending = client.get("/v1/paper/state").json()
    assert {item["id"]: item["state"] for item in pending["orders"]} == {
        "filled-x": "filled", "working-y": "open"
    }

    stopped = client.post("/v1/paper/kill", json={"reason": "operator test"})
    assert stopped.status_code == 200
    after = client.get("/v1/paper/state").json()
    assert after["killed"] is True
    assert {item["id"]: item["state"] for item in after["orders"]} == {
        "filled-x": "filled", "working-y": "cancelled"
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

    mismatch = client.post(
        "/v1/paper/reconcile", json={"external_units": {"X": 0}}
    )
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
