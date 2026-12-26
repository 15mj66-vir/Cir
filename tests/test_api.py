import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from akhand_arth.api import Settings, create_app, from_env
from akhand_arth.guardian_verifier import sign_guardian_payload

TOKEN = "t" * 32
AUTH = {"Authorization": f"Bearer {TOKEN}"}


@pytest.fixture
def start(tmp_path, costs, clock):
    def build():
        limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
        settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
        return TestClient(
            create_app(
                settings, TOKEN, tmp_path, clock=clock, allow_unguarded_for_tests=True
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


def test_guardian_protected_api_requires_signed_verdict(tmp_path, costs, clock):
    limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
    settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
    key = b"api-test-guardian-secret-key-material-at-least-32"
    client = TestClient(
        create_app(
            settings, TOKEN, tmp_path, clock=clock,
            guardian_keys={"risk-guardian-primary": key},
        ),
        headers=AUTH,
    )
    quote(client, clock)
    made = propose(client).json()
    assert "Risk Guardian verdict is required" in decide(client, made).json()["detail"]
    payload = {
        "guardian_id": "risk-guardian-primary",
        "nonce": "api-guardian-nonce-00000001",
        "proposal_hash": made["proposal_hash"],
        "decision": "allow",
        "veto": False,
        "issued_at": clock.now.isoformat(),
        "expires_at": (clock.now + timedelta(seconds=30)).isoformat(),
    }
    verdict = {**payload, "signature": sign_guardian_payload(payload, key)}
    response = decide(client, made, guardian_verdict=verdict)
    assert response.status_code == 200
    assert response.json()["state"] == "open"



def test_from_env_requires_server_side_guardian_keys(tmp_path, monkeypatch):
    settings = {
        "capital": 2_000_000,
        "costs": {
            "source": "test",
            "as_of": "2026-01-01",
            "brokerage_per_order": 20,
            "buy_tax_rate": 0.0001,
            "sell_tax_rate": 0.0005,
            "exchange_rate": 0.00005,
            "gst_rate": 0.18,
            "slippage_rate": 0.0005,
        },
        "limits": {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000},
        "owner": "owner",
    }
    (tmp_path / "settings.json").write_text(json.dumps(settings))
    monkeypatch.setenv("AKHAND_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("AKHAND_API_TOKEN", TOKEN)
    monkeypatch.delenv("AKHAND_GUARDIAN_KEYS_JSON", raising=False)
    with pytest.raises(ValueError, match="AKHAND_GUARDIAN_KEYS_JSON is required"):
        from_env()
    monkeypatch.setenv(
        "AKHAND_GUARDIAN_KEYS_JSON",
        '{"risk-guardian-primary":"70617065722d677561726469616e2d6b65792d6d6174657269616c2d33322d62797465732d6d696e696d756d"}',
    )
    app = from_env()
    with TestClient(app, headers=AUTH) as guarded:
        assert guarded.get("/health").json() == {"status": "ok", "mode": "paper"}


def test_create_app_rejects_unguarded_mode_by_default(tmp_path, costs, clock):
    limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
    settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
    with pytest.raises(ValueError, match="Risk Guardian keys are required"):
        create_app(settings, TOKEN, tmp_path, clock=clock)


def test_api_restart_after_failed_kill_and_torn_audit_stays_killed(
    start, tmp_path, monkeypatch
):
    from akhand_arth.store import SqliteStore

    def fail(*_args):
        raise OSError("disk full")

    client = start()
    with monkeypatch.context() as patch:
        patch.setattr(SqliteStore, "save", fail)
        reply = client.post("/v1/paper/kill", json={"reason": "test"})
    assert reply.status_code == 409 and "kill switch is on" in reply.json()["detail"]
    with (tmp_path / "audit.jsonl").open("ab") as handle:
        handle.write(b'{"seq"')
    again = start()
    state = again.get("/v1/paper/state").json()
    assert state["killed"] and state["notices"] and state["audit_intact"]
    assert again.post("/v1/paper/resume").json() == {"killed": False}
    assert start().get("/v1/paper/state").json()["notices"] == []


def test_api_emergency_kill_latch_survives_restart_and_requires_resume(
    tmp_path, costs, clock
):
    limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
    settings = Settings(capital=2_000_000, costs=costs, limits=limits, owner="owner")
    with TestClient(
        create_app(settings, TOKEN, tmp_path, clock=clock, allow_unguarded_for_tests=True),
        headers=AUTH,
    ) as first:
        assert first.post("/v1/paper/kill", json={"reason": "restart safety test"}).json()["killed"]
        assert first.get("/v1/paper/state").json()["killed"] is True

    with TestClient(
        create_app(settings, TOKEN, tmp_path, clock=clock, allow_unguarded_for_tests=True),
        headers=AUTH,
    ) as restarted:
        assert restarted.get("/v1/paper/state").json()["killed"] is True
        made = propose(restarted).json()
        denied = decide(restarted, made)
        assert denied.status_code == 409
        assert "kill switch is on" in denied.json()["detail"]
        assert restarted.post("/v1/paper/resume").json() == {"killed": False}
        assert restarted.get("/v1/paper/state").json()["killed"] is False

    with TestClient(
        create_app(settings, TOKEN, tmp_path, clock=clock, allow_unguarded_for_tests=True),
        headers=AUTH,
    ) as resumed:
        assert resumed.get("/v1/paper/state").json()["killed"] is False
