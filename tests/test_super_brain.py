import json
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from akhand_arth import super_brain as sb
from akhand_arth import synthetic
from akhand_arth.api import Settings, create_app
from akhand_arth.audit import AuditLog
from akhand_arth.cli import main
from akhand_arth.contracts import Side
from akhand_arth.strategies import Signal, Strategy

TOKEN = "t" * 32


def request(costs, n=400, seed=1, drift=0.0, **kw):
    bars = synthetic.bars(n, seed, drift)
    return sb.HubRequest(**{
        "run_id": "r1", "instrument": "X", "venue": "NSE", "timeframe": "1d", "source_ref": "test",
        "licensed": True, "bars": bars, "costs": costs} | kw)


def go(req, minutes=1, **kw):
    return sb.run_hub(req, now=req.bars[-1].time + timedelta(minutes=minutes), **kw)


def by_id(result):
    return {d.department_id: d for d in result.departments}


@pytest.fixture
def always_wins(monkeypatch):
    """A planted pattern: rising bars and a rule that buys every one of them."""
    rule = Strategy("planted", "1", 60, lambda b: Signal(
        side=Side.BUY, stop_distance=b[-1].close * 0.01, reason="planted"))
    monkeypatch.setattr(sb, "library", lambda: {"planted": lambda: rule})


def trending(costs, n=605, **kw):
    """Steady rise with a sharp dip every few bars, so there are many closed winners."""
    bars, price, out = synthetic.bars(n, 3, 0, 0.001), 100.0, []
    for i, b in enumerate(bars):
        step = 0.96 if i % 10 == 9 else 1.009 + 0.0007 * (i % 4)
        close = price * step
        out.append(b.model_copy(update={
            "open": price, "close": close, "high": max(price, close) * 1.0005,
            "low": min(price, close) * 0.9995}))
        price = close
    return request(costs, bars=out, **kw)


def test_all_21_departments_report_and_noise_gives_no_trade(costs):
    result = go(request(costs))
    assert len(result.departments) == 21 == len(sb.DEPARTMENTS)
    assert result.decision == "NO_TRADE" and result.proposal is None and result.reasons
    got = by_id(result)
    for i in ("fundamental-analysis", "options-intelligence", "futures-commodities", "order-flow",
              "news-events"):
        assert got[i].status is sb.Status.NO_DATA
    assert not [d for d in result.departments if d.status is sb.Status.ERROR]
    assert got["money-making"].metrics["trend"]
    json.dumps(result.model_dump(mode="json"), allow_nan=False)


def test_proven_edge_reaches_a_sized_paper_proposal(costs, always_wins):
    result = go(trending(costs))
    assert result.decision == "PAPER_PROPOSAL", result.reasons
    p = result.proposal
    assert p.execution_mode == "paper" and p.estimated_loss <= 10_000
    assert p.stop_price < p.entry_price
    assert p.lots * p.entry_price <= 2_000_000 * 1.0001
    assert result.human_approval_required and by_id(result)["execution"].status is sb.Status.OK


@pytest.mark.parametrize(("change", "minutes", "department"), [
    ({"licensed": False}, 1, "data-engineering"),
    ({}, 60, "data-engineering"),
    ({}, -5, "data-engineering"),
    ({"kill_switch": True}, 1, "security-governance"),
    ({"open_risks": [{"instrument": "X", "planned_loss": 10_000, "notional": 1}]}, 1,
     "capital-allocation"),
    ({"future": {"price": 100, "expires_at": "2020-01-01T00:00:00Z"}}, 1, "futures-commodities"),
])
def test_each_gate_alone_stops_the_same_good_trade(
    costs, always_wins, change, minutes, department
):
    result = go(trending(costs, **change), minutes)
    assert result.decision == "NO_TRADE" and result.proposal is None
    blocked = [d.department_id for d in result.departments if d.status is sb.Status.BLOCKED]
    assert blocked == [department]


def test_risk_engine_refusal_stops_the_trade(costs, always_wins, monkeypatch):
    real = sb.evaluate_risk
    monkeypatch.setattr(sb, "evaluate_risk", lambda r: real(r.model_copy(update={"capital": 1.0})))
    result = go(trending(costs))
    assert result.proposal is None
    assert by_id(result)["risk-management"].status is sb.Status.BLOCKED
    assert by_id(result)["capital-allocation"].status is sb.Status.NO_DATA


def test_event_blackout_and_broken_department_stop_the_trade(costs, always_wins, monkeypatch):
    req = trending(costs)
    event = {"name": "RBI", "starts_at": req.bars[-1].time, "impact": "high", "source_ref": "s"}
    assert "RBI" in " ".join(go(trending(costs, scheduled_events=[event])).reasons)

    def boom(*a):
        raise RuntimeError("broken")

    monkeypatch.setattr(sb, "assess_cycles", boom)
    result = go(req)
    assert result.decision == "NO_TRADE"
    assert by_id(result)["market-cycle"].status is sb.Status.ERROR


def test_unrecordable_run_gives_no_trade(costs, always_wins):
    log = AuditLog()
    log.record("x", "y")
    log.entries[0]["action"] = "changed"
    result = go(trending(costs), audit=log)
    assert result.proposal is None and "the run could not be recorded" in result.reasons


def test_departments_against_the_trade_block_it(costs, monkeypatch):
    short = Strategy("short", "1", 60, lambda b: Signal(
        side=Side.SELL, stop_distance=b[-1].close * 0.01, reason="planted"))
    monkeypatch.setattr(sb, "library", lambda: {"short": lambda: short})
    req = trending(costs)
    monkeypatch.setattr(sb, "MIN_EXPECTANCY_R", -9)
    monkeypatch.setattr(sb, "MIN_PROFIT_FACTOR", 0)
    monkeypatch.setattr(sb, "MIN_T", -99)
    monkeypatch.setattr(sb, "holm_adjust", lambda p: [0.0] * len(p))
    assert any("do not support" in r for r in go(req).reasons)


def test_optional_inputs_are_used(costs):
    req = request(costs)
    spot, at = req.bars[-1].close, req.bars[-1].time
    period = {"revenue": 100, "operating_income": 20, "net_income": 10, "total_assets": 200,
              "total_equity": 100, "total_debt": 10, "current_assets": 60,
              "current_liabilities": 50, "operating_cash_flow": 12, "capital_expenditure": 2,
              "diluted_shares": 1}
    full = request(
        costs, benchmark_closes=[b.close for b in req.bars],
        option={"kind": "call", "strike": spot, "years": 0.1, "market_price": spot * 0.03},
        future={"price": spot * 1.01, "expires_at": at + timedelta(days=30)},
        flow={"mid": 1, "microprice": 1, "spread_bps": 1, "depth_imbalance": 0.5,
              "order_flow_imbalance": 0.5, "cumulative_delta": 1, "delta_ratio": 0.5,
              "unclassified_ratio": 0, "absorption": None},
        news=[], fundamentals={
            "issuer_id": "X", "symbol": "X", "data_as_of": at.date(),
            "periods": [period | {"period_end": "2019-03-31"},
                        period | {"period_end": "2019-12-31", "revenue": 120}]},
    )
    got = by_id(go(full))
    assert not [d for d in got.values() if d.status in (sb.Status.ERROR, sb.Status.NO_DATA)
                and d.department_id not in ("risk-management", "capital-allocation", "execution")]
    assert got["futures-commodities"].metrics["annual_carry"] == pytest.approx(0.121, abs=0.002)
    assert got["options-intelligence"].metrics["implied_vol"] > 0
    assert got["order-flow"].stance == "bullish"
    assert got["quantitative-research"].metrics["benchmark_beta"] == pytest.approx(1)


def test_request_validation(costs):
    bars = synthetic.bars(61)
    with pytest.raises(ValueError):
        request(costs, bars=[bars[1], bars[0], *bars[2:]])
    with pytest.raises(ValueError):
        request(costs, benchmark_closes=[1.0])
    with pytest.raises(ValueError):
        sb.run_hub(request(costs), now=bars[-1].time.replace(tzinfo=None))


def test_api_runs_hub_and_server_settings_win(tmp_path, costs, clock):
    limits = {"max_open_risk": 20_000, "max_open_trades": 2, "max_daily_loss": 10_000}
    app = create_app(Settings(capital=2_000_000, costs=costs, limits=limits, owner="o"),
                     TOKEN, tmp_path, clock=clock)
    req = request(costs, capital=9e12)
    clock.now = req.bars[-1].time + timedelta(minutes=1)
    body = req.model_dump(mode="json")
    assert TestClient(app).post("/v1/hub/run", json=body).status_code == 401
    client = TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"})
    assert len(client.get("/v1/hub/departments").json()["departments"]) == 21
    out = client.post("/v1/hub/run", json=body)
    assert out.status_code == 200 and len(out.json()["departments"]) == 21
    assert client.post("/v1/paper/kill", json={"reason": "test"}).status_code == 200
    out = client.post("/v1/hub/run", json=body).json()
    assert "Security & Governance: kill switch is ON" in out["reasons"]
    assert AuditLog(tmp_path / "hub_audit.jsonl").verify()


def test_cli_hub(tmp_path, capsys):
    rows = ["time,open,high,low,close,volume"] + [
        f"{b.time.isoformat()},{b.open},{b.high},{b.low},{b.close},{b.volume}"
        for b in synthetic.bars(120)]
    path = tmp_path / "bars.csv"
    path.write_text("\n".join(rows))
    assert main(["hub", "--bars", str(path), "--costs", "config/costs.example.json",
                 "--instrument", "X"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["decision"] == "NO_TRADE" and "not licensed" in " ".join(out["reasons"])
