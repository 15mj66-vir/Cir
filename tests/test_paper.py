import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.audit import AuditLog
from akhand_arth.cli import demo, main
from akhand_arth.contracts import ApprovalDecision, Side
from akhand_arth.data_quality import QualityReport
from akhand_arth.paper import GateError, OrderState, PaperBroker, PortfolioLimits
from akhand_arth.store import SqliteStore

GOOD = QualityReport()


def test_happy_path_with_partial_fill_trail_and_stop(broker, make):
    order = broker.submit(*make(), GOOD)
    broker.on_quote("X", 99.9, 100, 120)
    assert (order.state, order.filled) == (OrderState.PARTIAL, 100)
    broker.on_quote("X", 99.9, 100, 1000)
    assert (order.state, order.filled) == (OrderState.FILLED, 500)
    assert broker.trail_stop("p1", 110, 2, 2) == 106
    assert broker.trail_stop("p1", 100, 2, 2) == 106  # never moves back
    broker.on_quote("X", 105, 105.1, 1000)
    assert not broker.positions and broker.realised_today > 0 and broker.audit.verify()


def test_submit_is_idempotent(broker, make):
    p, a = make()
    assert broker.submit(p, a, GOOD) is broker.submit(p, a, GOOD)
    with pytest.raises(GateError, match="already used"):
        broker.submit(*make(lots=9), GOOD)


def test_approval_gates(broker, make, clock):
    p, yes = make()
    cases = {
        "did not approve": make(decision=ApprovalDecision.NO),
        "different proposal": (make(lots=11)[0], yes),
        "too old": make(at=clock.now - timedelta(minutes=6)),
        "dated in the future": make(at=clock.now + timedelta(minutes=1)),
        "expired": make(expires_at=clock.now),
        "0.5% rule": make(lots=1000),
    }
    for reason, pair in cases.items():
        with pytest.raises(GateError, match=reason):
            broker.submit(*pair, GOOD)
    with pytest.raises(GateError, match="stale"):
        broker.submit(p, yes, QualityReport(["stale data"]))
    assert not broker.orders


def test_understated_loss_does_not_help(broker, make):
    with pytest.raises(GateError, match="0.5% rule"):
        broker.submit(*make(lots=100, estimated_loss=1), GOOD)


def test_portfolio_limits(broker, make):
    broker.submit(*make("a", instrument="A", lots=15), GOOD)
    with pytest.raises(GateError, match="already active"):
        broker.submit(*make("a2", instrument="A"), GOOD)
    broker.submit(*make("b", instrument="B", lots=15), GOOD)
    with pytest.raises(GateError, match="open-risk"):
        broker.submit(*make("c", instrument="C", lots=15), GOOD)


def test_daily_loss_blocks_then_resets(broker, make, clock):
    broker.submit(*make(lots=30), GOOD)
    broker.on_quote("X", 99.9, 100, 1e6)
    broker.on_quote("X", 94, 94.1, 1e6)
    assert broker.realised_today < -5000
    with pytest.raises(GateError, match="daily loss"):
        broker.submit(*make("p2"), GOOD)
    clock.now += timedelta(days=1)
    later = {"at": clock.now, "expires_at": clock.now + timedelta(minutes=5)}
    assert broker.submit(*make("p3", **later), GOOD)


def test_kill_switch(broker, make):
    broker.submit(*make(), GOOD)
    broker.on_quote("X", 99.9, 100, 100)
    assert broker.kill("owner", "test") == ["p1"]
    broker.on_quote("X", 99.9, 100, 1000)
    assert broker.positions["p1"].units == 100
    with pytest.raises(GateError, match="kill switch"):
        broker.submit(*make("p2", instrument="Y"), GOOD)
    broker.on_quote("X", 94, 94.1, 1000)  # stops still protect while killed
    assert not broker.positions
    broker.resume("owner")
    assert broker.submit(*make("p3"), GOOD)


def test_order_never_refills_after_exit(broker, make):
    order = broker.submit(*make(), GOOD)
    broker.on_quote("X", 99.9, 100, 100)
    broker.close("p1", 99.5, "owner")
    broker.on_quote("X", 99.8, 99.9, 1000)
    assert order.state is OrderState.CANCELLED and not broker.positions


def test_expiry_and_gap_past_stop_cancel_entry(broker, make, clock):
    gap = broker.submit(*make(), GOOD)
    broker.on_quote("X", 93.9, 94, 1000)
    assert gap.state is OrderState.CANCELLED and not broker.positions
    late = broker.submit(*make("p2"), GOOD)
    clock.now += timedelta(hours=1)
    broker.on_quote("X", 99.9, 100, 1000)
    assert late.state is OrderState.CANCELLED


def test_short_trade(broker, make):
    broker.submit(*make(side=Side.SELL, stop_price=105), GOOD)
    broker.on_quote("X", 100, 100.1, 1000)
    assert broker.reconcile({"X": -500}) == []
    broker.on_quote("X", 105.9, 106, 1000)
    assert broker.realised_today < -2900


def test_reconcile_mismatch_kills(broker):
    assert broker.reconcile({"X": 50}) == ["X"] and broker.killed


def test_wrong_side_stop_and_live_mode_are_impossible(make):
    for bad in ({"stop_price": 105}, {"execution_mode": "live"}):
        with pytest.raises(ValidationError):
            make(**bad)


def test_audit_detects_tampering(tmp_path):
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    log.record("a", "x", value=1)
    log.record("b", "x")
    assert len(AuditLog(path).entries) == 2
    path.write_text(path.read_text().replace('"value": 1', '"value": 2'))
    with pytest.raises(ValueError):
        AuditLog(path)


@pytest.mark.parametrize(
    "answer,expected", [("yes", "audit intact: True"), ("", "did not approve")]
)
def test_demo(capsys, answer, expected):
    assert demo(lambda _: answer) == 0
    assert expected in capsys.readouterr().out


@pytest.mark.parametrize("extra", [[], ["--walk-forward", "300", "100"]])
def test_backtest_command(tmp_path, capsys, extra):
    from pathlib import Path

    from akhand_arth import synthetic

    path = tmp_path / "bars.csv"
    rows = [
        f"{b.time.isoformat()},{b.open},{b.high},{b.low},{b.close},{b.volume}"
        for b in synthetic.bars(500)
    ]
    path.write_text("time,open,high,low,close,volume\n" + "\n".join(rows))
    costs = Path(__file__).parents[1] / "config" / "costs.example.json"
    main(
        [
            "backtest",
            "--bars",
            str(path),
            "--costs",
            str(costs),
            "--strategy",
            "liquidity-sweep",
            *extra,
        ]
    )
    assert json.loads(capsys.readouterr().out)["bars"] == 500


def test_restart_keeps_positions_stops_kill_and_idempotency(tmp_path, broker, make, costs, clock):
    path = tmp_path / "paper.db"

    def start():
        return PaperBroker(2_000_000, costs, broker.limits, clock=clock, store=SqliteStore(path))

    first = start()
    first.submit(*make(), GOOD)
    first.on_quote("X", 99.9, 100, 100)
    first.trail_stop("p1", 110, 5, 2)
    second = start()
    assert second.positions == first.positions and second.positions["p1"].stop == 100
    assert second.submit(*make(), GOOD).filled == 100  # same order, not a new one
    second.kill("owner", "test")
    third = start()
    assert third.killed and third.orders["p1"].state is OrderState.CANCELLED
    third.on_quote("X", 99, 99.1, 1000)  # the trailed stop still works after two restarts
    assert not start().positions and start().realised_today == third.realised_today < 0



@pytest.mark.parametrize(
    "body,match",
    [
        ("{broken", "invalid JSON"),
        (
            ('{"orders": {}, "positions": {}, '
             '"killed": "false", "day": "2026-12-20", "realised_today": 0}'),
            "killed must be boolean",
        ),
        (
            ('{"orders": {}, "positions": {}, "killed": false, '
             '"day": "not-a-date", "realised_today": 0}'),
            "invalid trading day",
        ),
        (
            ('{"orders": {}, "positions": {}, "killed": false, '
             '"day": "2026-12-20", "realised_today": NaN}'),
            "invalid JSON",
        ),
        (
            ('{"orders": {}, "positions": {"orphan": [1, 2, 3]}, '
             '"killed": false, "day": "2026-12-20", "realised_today": 0}'),
            "no matching order",
        ),
    ],
)
def test_store_rejects_corrupt_or_incompatible_state(tmp_path, body, match):
    path = tmp_path / "corrupt.db"
    store = SqliteStore(path)
    store._db.execute("INSERT INTO state VALUES (1, ?)", (body,))
    with pytest.raises(ValueError, match=match):
        store.load()
    store.close()


def test_store_rejects_non_finite_state_on_save(tmp_path):
    store = SqliteStore(tmp_path / "invalid.db")
    invalid = {
        "orders": {},
        "positions": {},
        "killed": False,
        "day": "2026-12-20",
        "realised_today": float("nan"),
    }
    with pytest.raises(ValueError, match="finite number"):
        store.save(invalid)
    store.close()


def test_cancel_persistence_failure_restores_working_order(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    original_save = broker._store.save

    def fail_save(_state):
        raise RuntimeError("simulated cancel persistence failure")

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="cancel persistence failure"):
        broker.cancel(order.key, "owner")
    assert order.state is OrderState.OPEN

    monkeypatch.setattr(broker._store, "save", original_save)
    broker.cancel(order.key, "owner")
    restarted = _guarded_broker(tmp_path, costs, clock, limits)
    assert restarted.orders[order.key].state is OrderState.CANCELLED


def test_kill_and_resume_persistence_failures_restore_switch_state(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    original_save = broker._store.save

    def fail_save(_state):
        raise RuntimeError("simulated switch persistence failure")

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="switch persistence failure"):
        broker.kill("owner", "test")
    assert not broker.killed

    monkeypatch.setattr(broker._store, "save", original_save)
    broker.kill("owner", "test")
    assert broker.killed

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="switch persistence failure"):
        broker.resume("owner")
    assert broker.killed


def test_trailing_stop_persistence_failure_restores_previous_stop(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 0.1,
        proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    position = broker.positions[proposal.proposal_id]
    previous_stop = position.stop
    original_save = broker._store.save

    def fail_save(_state):
        raise RuntimeError("simulated trailing-stop persistence failure")

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="trailing-stop persistence failure"):
        broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2)
    assert position.stop == previous_stop

    monkeypatch.setattr(broker._store, "save", original_save)
    assert broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2) > previous_stop
