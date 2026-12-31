import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.audit import AuditLog
from akhand_arth.audit_outbox import SqliteAuditOutbox
from akhand_arth.cli import demo, main
from akhand_arth.contracts import ApprovalDecision, Side
from akhand_arth.data_quality import QualityReport
from akhand_arth.guardian_nonce_ledger import GuardianNonceLedger
from akhand_arth.guardian_verifier import GuardianVerdictVerifier, sign_guardian_payload
from akhand_arth.paper import GateError, OrderState, PaperBroker, PortfolioLimits
from akhand_arth.store import SqliteStore

GOOD = QualityReport()


class SimulatedStoreInterruption(BaseException):
    """Exercise BaseException rollback without aborting the pytest session."""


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



def _guardian_verdict(proposal, clock, *, nonce="paper-guardian-nonce-0001", **changes):
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    payload = {
        "guardian_id": "risk-guardian-primary",
        "nonce": nonce,
        "proposal_hash": proposal.digest,
        "decision": "allow",
        "veto": False,
        "issued_at": clock.now.isoformat(),
        "expires_at": (clock.now + timedelta(seconds=30)).isoformat(),
    }
    payload.update(changes)
    return {**payload, "signature": sign_guardian_payload(payload, key)}


def _guarded_broker(tmp_path, costs, clock, limits):
    store = SqliteStore(tmp_path / "guardian-paper.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier(
        {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
    )
    return PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger,
    )


def test_guardian_verdict_and_nonce_are_required_and_consumed_atomically(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    with pytest.raises(GateError, match="verdict is required"):
        broker.submit(proposal, approval, GOOD)
    verdict = _guardian_verdict(proposal, clock)
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert order.key == proposal.proposal_id
    assert broker._guardian_nonce_ledger.contains(
        "risk-guardian-primary", verdict["nonce"], proposal.digest
    )
    restarted = _guarded_broker(tmp_path, costs, clock, limits)
    assert restarted.orders[proposal.proposal_id].proposal.digest == proposal.digest
    with pytest.raises(GateError, match="already consumed"):
        other, other_approval = make("p2", instrument="Y")
        replay = _guardian_verdict(other, clock, nonce=verdict["nonce"])
        restarted.submit(other, other_approval, GOOD, guardian_verdict=replay)


def test_guardian_rejects_bad_signature_without_order_or_nonce(tmp_path, costs, clock, make):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    verdict["signature"] = "0" * 64
    with pytest.raises(GateError, match="signature is invalid"):
        broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert not broker.orders
    assert not broker._guardian_nonce_ledger.contains(
        "risk-guardian-primary", verdict["nonce"], proposal.digest
    )


def test_guardian_configuration_requires_shared_durable_store(tmp_path, costs):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key})
    store = SqliteStore(tmp_path / "guarded-no-store.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    with pytest.raises(ValueError, match="durable SqliteStore"):
        PaperBroker(
            2_000_000, costs, limits,
            guardian_verifier=verifier, guardian_nonce_ledger=ledger,
        )


def test_guardian_submit_rolls_back_nonce_when_order_persistence_fails(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    original_save = broker._store.save_in_transaction

    def fail_after_nonce(_state):
        raise RuntimeError("simulated paper-state persistence failure")

    monkeypatch.setattr(broker._store, "save_in_transaction", fail_after_nonce)
    with pytest.raises(RuntimeError, match="persistence failure"):
        broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)

    assert not broker.orders
    assert not broker._guardian_nonce_ledger.contains(
        "risk-guardian-primary", verdict["nonce"], proposal.digest
    )
    assert broker._store.load() is None

    monkeypatch.setattr(broker._store, "save_in_transaction", original_save)
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert order.key == proposal.proposal_id
    assert broker._guardian_nonce_ledger.contains(
        "risk-guardian-primary", verdict["nonce"], proposal.digest
    )



def test_close_persistence_failure_preserves_in_memory_position_and_pnl(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 1,
        proposal.entry_price - 0.9,
        proposal.lots * proposal.lot_size,
    )
    assert proposal.proposal_id in broker.positions
    before_pnl = broker.realised_today

    def fail_save(_state):
        raise RuntimeError("simulated close persistence failure")

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="close persistence failure"):
        broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")

    assert proposal.proposal_id in broker.positions
    assert broker.realised_today == before_pnl


def test_fill_persistence_failure_restores_order_and_position(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    before_state, before_average = order.state, order.average

    def fail_save(_state):
        raise RuntimeError("simulated fill persistence failure")

    monkeypatch.setattr(broker._store, "save", fail_save)
    with pytest.raises(RuntimeError, match="fill persistence failure"):
        broker.on_quote(
            proposal.instrument,
            proposal.entry_price - 0.1,
            proposal.entry_price,
            proposal.lots * proposal.lot_size,
        )

    assert order.filled == 0
    assert order.state is before_state
    assert order.average == before_average
    assert proposal.proposal_id not in broker.positions


def test_store_transaction_rolls_back_on_base_exception(tmp_path):
    store = SqliteStore(tmp_path / "interrupted.db")
    initial = {
        "orders": {},
        "positions": {},
        "killed": False,
        "day": "2026-12-29",
        "realised_today": 0.0,
    }
    store.save(initial)

    interrupted = initial | {"realised_today": -123.0}
    with pytest.raises(SimulatedStoreInterruption):
        with store.transaction():
            store.save_in_transaction(interrupted)
            raise SimulatedStoreInterruption("simulated process interruption")

    assert store.load() == initial
    assert not store.connection.in_transaction
    store.close()


def test_guardian_nonce_and_paper_state_roll_back_on_base_exception(tmp_path):
    store = SqliteStore(tmp_path / "guardian-interrupted.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    nonce = "interrupted-guardian-nonce-001"
    digest = "0" * 64
    initial = {
        "orders": {},
        "positions": {},
        "killed": False,
        "day": "2026-12-29",
        "realised_today": 0.0,
    }
    store.save(initial)

    with pytest.raises(SimulatedStoreInterruption):
        with store.transaction():
            ledger.consume_in_transaction(
                "risk-guardian-primary", nonce, digest
            )
            store.save_in_transaction(initial | {"realised_today": -1.0})
            raise SimulatedStoreInterruption("simulated interruption before commit")

    assert not ledger.contains("risk-guardian-primary", nonce, digest)
    assert store.load() == initial
    assert not store.connection.in_transaction
    ledger.close()
    store.close()


def test_guardian_nonce_consume_rolls_back_on_base_exception(tmp_path, monkeypatch):
    ledger = GuardianNonceLedger(tmp_path / "nonce-interrupted.db")
    original = ledger.consume_in_transaction
    nonce = "guardian-consume-interrupt-0001"
    digest = "1" * 64

    def interrupt_after_insert(*args, **kwargs):
        original(*args, **kwargs)
        raise SimulatedStoreInterruption("simulated interruption before nonce commit")

    monkeypatch.setattr(ledger, "consume_in_transaction", interrupt_after_insert)
    with pytest.raises(SimulatedStoreInterruption):
        ledger.consume("risk-guardian-primary", nonce, digest)

    assert not ledger.contains("risk-guardian-primary", nonce, digest)
    assert not ledger._db.in_transaction
    ledger.close()

def test_resume_persistence_interruption_keeps_kill_switch_latched(
    tmp_path, costs, clock, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=SqliteStore(tmp_path / "resume.db")
    )
    broker.kill("owner", "test")
    assert broker.killed
    persisted_before = broker._store.load()
    assert persisted_before["killed"] is True

    def interrupt_save(_state):
        raise SimulatedStoreInterruption("simulated interruption during resume persistence")

    monkeypatch.setattr(broker._store, "save", interrupt_save)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during resume"):
        broker.resume("owner")

    assert broker.killed is True
    assert broker._store.load() == persisted_before
    assert not broker._store.connection.in_transaction
    broker._store.close()



def test_fill_interruption_restores_order_and_position(tmp_path, costs, clock, make, monkeypatch):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)

    def interrupt_save(_state):
        raise SimulatedStoreInterruption("simulated interruption during fill persistence")

    monkeypatch.setattr(broker._store, "save", interrupt_save)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during fill"):
        broker.on_quote(
            proposal.instrument,
            proposal.entry_price - 0.1,
            proposal.entry_price,
            proposal.lots * proposal.lot_size,
        )

    assert order.filled == 0
    assert order.state is OrderState.OPEN
    assert order.average == 0
    assert proposal.proposal_id not in broker.positions


def test_close_interruption_restores_position_and_realised_pnl(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 1,
        proposal.entry_price - 0.9,
        proposal.lots * proposal.lot_size,
    )
    before_pnl = broker.realised_today

    def interrupt_save(_state):
        raise SimulatedStoreInterruption("simulated interruption during close persistence")

    monkeypatch.setattr(broker._store, "save", interrupt_save)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during close"):
        broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")

    assert proposal.proposal_id in broker.positions
    assert broker.realised_today == before_pnl


def test_cancel_interruption_restores_working_order(tmp_path, costs, clock, make, monkeypatch):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))

    def interrupt_save(_state):
        raise SimulatedStoreInterruption("simulated interruption during cancel persistence")

    monkeypatch.setattr(broker._store, "save", interrupt_save)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during cancel"):
        broker.cancel(proposal.proposal_id, "owner")

    assert broker.orders[proposal.proposal_id].state is OrderState.OPEN
    assert not broker._store.connection.in_transaction


def test_trail_stop_interruption_restores_previous_stop(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 1,
        proposal.entry_price - 0.9,
        proposal.lots * proposal.lot_size,
    )
    position = broker.positions[proposal.proposal_id]
    previous_stop = position.stop

    def interrupt_save(_state):
        raise SimulatedStoreInterruption("simulated interruption during stop persistence")

    monkeypatch.setattr(broker._store, "save", interrupt_save)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during stop"):
        broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2)

    assert position.stop == previous_stop
    assert broker.positions[proposal.proposal_id].stop == previous_stop
    assert not broker._store.connection.in_transaction



def test_kill_persistence_interruption_keeps_in_memory_gate_closed(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(
        proposal,
        approval,
        GOOD,
        guardian_verdict=_guardian_verdict(proposal, clock),
    )

    original_save_lifecycle_event = broker._save_lifecycle_event

    def interrupt_lifecycle_event(_event_id, _payload):
        raise SimulatedStoreInterruption("simulated interruption during kill persistence")

    monkeypatch.setattr(broker, "_save_lifecycle_event", interrupt_lifecycle_event)
    with pytest.raises(SimulatedStoreInterruption, match="interruption during kill"):
        broker.kill("owner", "test interruption")
    monkeypatch.setattr(broker, "_save_lifecycle_event", original_save_lifecycle_event)

    assert broker.killed is True
    assert broker.orders[proposal.proposal_id].state is OrderState.OPEN
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 0.1,
        proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    assert broker.orders[proposal.proposal_id].filled == 0
    assert proposal.proposal_id not in broker.positions
    assert not broker._store.connection.in_transaction
    broker._store.close()



def test_killed_broker_still_executes_protective_stop(tmp_path, costs, clock, make):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    broker.submit(
        proposal,
        approval,
        GOOD,
        guardian_verdict=_guardian_verdict(proposal, clock),
    )
    broker.on_quote(
        proposal.instrument,
        proposal.entry_price - 0.1,
        proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    assert proposal.proposal_id in broker.positions

    broker.kill("owner", "protective-stop regression")
    assert broker.killed is True

    broker.on_quote(
        proposal.instrument,
        proposal.stop_price - 0.1,
        proposal.stop_price,
        proposal.lots * proposal.lot_size,
    )

    assert proposal.proposal_id not in broker.positions
    assert broker.killed is True
    assert not broker._store.connection.in_transaction
    broker._store.close()


def test_concurrent_guarded_brokers_accept_shared_nonce_for_only_one_order(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    first = _guarded_broker(tmp_path, costs, clock, limits)
    second = _guarded_broker(tmp_path, costs, clock, limits)
    first_proposal, first_approval = make("concurrent-a", instrument="X")
    second_proposal, second_approval = make("concurrent-b", instrument="Y")
    shared_nonce = "concurrent-shared-guardian-nonce-001"
    attempts = (
        (first, first_proposal, first_approval,
         _guardian_verdict(first_proposal, clock, nonce=shared_nonce)),
        (second, second_proposal, second_approval,
         _guardian_verdict(second_proposal, clock, nonce=shared_nonce)),
    )

    def submit(item):
        broker, proposal, approval, verdict = item
        try:
            broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
            return ("accepted", proposal.proposal_id)
        except GateError as exc:
            return ("rejected", str(exc))

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(submit, attempts))

    assert sum(result[0] == "accepted" for result in results) == 1
    rejected = [result[1] for result in results if result[0] == "rejected"]
    assert len(rejected) == 1
    assert "nonce rejected" in rejected[0]

    restarted = _guarded_broker(tmp_path, costs, clock, limits)
    assert len(restarted.orders) == 1
    saved_id = next(iter(restarted.orders))
    saved = restarted.orders[saved_id]
    assert saved.proposal.proposal_id == saved_id
    assert first._guardian_nonce_ledger.contains(
        "risk-guardian-primary", shared_nonce, saved.proposal.digest
    )
    assert not first._store.connection.in_transaction
    assert not second._store.connection.in_transaction

    first._guardian_nonce_ledger.close()
    second._guardian_nonce_ledger.close()
    first._store.close()
    second._store.close()
    restarted._guardian_nonce_ledger.close()
    restarted._store.close()


def test_commit_time_constraint_failure_rolls_back_guardian_nonce_and_paper_state(
    tmp_path, costs, clock, make
):
    import sqlite3

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)
    db = broker._store.connection
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("CREATE TABLE parent_guard (value TEXT PRIMARY KEY)")
    db.execute(
        "CREATE TABLE deferred_guard ("
        "value TEXT REFERENCES parent_guard(value) DEFERRABLE INITIALLY DEFERRED)"
    )

    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        with broker._store.transaction():
            broker._guardian_nonce_ledger.consume_in_transaction(
                "risk-guardian-primary", verdict["nonce"], proposal.digest,
                consumed_at=clock.now,
            )
            broker._store.save_in_transaction(broker._state_payload())
            db.execute("INSERT INTO deferred_guard(value) VALUES ('missing')")

    assert not db.in_transaction
    assert not broker._guardian_nonce_ledger.contains(
        "risk-guardian-primary", verdict["nonce"], proposal.digest
    )
    assert broker._store.load() is None
    broker._guardian_nonce_ledger.close()
    broker._store.close()



def test_guardian_submit_enqueues_audit_intent_in_shared_transaction(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-outbox.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier(
        {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
    )
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)

    broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)

    events = outbox.pending()
    assert len(events) == 1
    assert events[0].event_id == f"paper-order-submitted:{proposal.proposal_id}"
    assert events[0].payload == {
        "type": "paper_order_submitted",
        "proposal_id": proposal.proposal_id,
        "proposal_hash": proposal.digest,
        "guardian_id": "risk-guardian-primary",
    }
    assert ledger.contains("risk-guardian-primary", verdict["nonce"], proposal.digest)
    assert store.load()["orders"][proposal.proposal_id][2] == "open"
    store.close()


def test_guardian_submit_rolls_back_nonce_and_order_when_outbox_enqueue_fails(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-outbox-failure.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier(
        {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
    )
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)

    def fail_enqueue(*_args, **_kwargs):
        raise RuntimeError("simulated outbox persistence failure")

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_enqueue)
    with pytest.raises(RuntimeError, match="outbox persistence failure"):
        broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)

    assert not broker.orders
    assert store.load() is None
    assert not ledger.contains("risk-guardian-primary", verdict["nonce"], proposal.digest)
    assert outbox.pending() == []
    assert not store.connection.in_transaction

    monkeypatch.undo()
    broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert len(outbox.pending()) == 1
    store.close()


def test_paper_broker_rejects_outbox_on_different_sqlite_connection(
    tmp_path, costs, clock
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "paper-primary.db")
    other_store = SqliteStore(tmp_path / "paper-other.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(other_store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    with pytest.raises(ValueError, match="share the paper store connection"):
        PaperBroker(
            2_000_000, costs, limits, clock=clock, store=store,
            guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
        )
    store.close()
    other_store.close()


def test_guardian_fill_enqueues_audit_intent_with_persisted_fill_state(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-fill-outbox.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier(
        {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
    )
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(
        proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock)
    )

    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )

    fills = [event for event in outbox.pending() if event.payload["type"] == "paper_order_fill"]
    assert len(fills) == 1
    assert fills[0].event_id == (
        f"paper-order-fill:{proposal.proposal_id}:"
        f"{proposal.lots * proposal.lot_size:.17g}"
    )
    assert fills[0].payload["proposal_hash"] == proposal.digest
    assert fills[0].payload["order_state"] == OrderState.FILLED.value
    assert store.load()["orders"][proposal.proposal_id][2] == OrderState.FILLED.value
    store.close()


def test_fill_outbox_failure_rolls_back_persisted_and_in_memory_fill(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-fill-outbox-failure.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier(
        {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
    )
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(
        proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock)
    )
    original_enqueue = outbox.enqueue_in_transaction

    def fail_fill_enqueue(event_id, payload, **kwargs):
        if payload.get("type") == "paper_order_fill":
            raise RuntimeError("simulated fill audit enqueue failure")
        return original_enqueue(event_id, payload, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_fill_enqueue)
    with pytest.raises(RuntimeError, match="fill audit enqueue failure"):
        broker.on_quote(
            proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
            proposal.lots * proposal.lot_size,
        )

    order = broker.orders[proposal.proposal_id]
    assert order.filled == 0
    assert order.state is OrderState.OPEN
    assert proposal.proposal_id not in broker.positions
    assert store.load()["orders"][proposal.proposal_id][2] == OrderState.OPEN.value
    assert not any(event.payload["type"] == "paper_order_fill" for event in outbox.pending())
    assert not store.connection.in_transaction

    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    fill_events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_fill"
    ]
    assert len(fill_events) == 1
    store.close()


def test_guardian_cancel_enqueues_audit_intent_with_persisted_cancel_state(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-cancel-outbox.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))

    broker.cancel(proposal.proposal_id, "owner")

    events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_cancelled"
    ]
    assert len(events) == 1
    assert events[0].event_id == f"paper-order-cancelled:{proposal.proposal_id}:0"
    assert events[0].payload["proposal_hash"] == proposal.digest
    assert store.load()["orders"][proposal.proposal_id][2] == OrderState.CANCELLED.value
    store.close()


def test_cancel_outbox_failure_rolls_back_persisted_and_in_memory_cancel(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-cancel-outbox-failure.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    original_enqueue = outbox.enqueue_in_transaction

    def fail_cancel_enqueue(event_id, payload, **kwargs):
        if payload.get("type") == "paper_order_cancelled":
            raise RuntimeError("simulated cancel audit enqueue failure")
        return original_enqueue(event_id, payload, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_cancel_enqueue)
    with pytest.raises(RuntimeError, match="cancel audit enqueue failure"):
        broker.cancel(proposal.proposal_id, "owner")

    assert broker.orders[proposal.proposal_id].state is OrderState.OPEN
    assert store.load()["orders"][proposal.proposal_id][2] == OrderState.OPEN.value
    assert not any(event.payload["type"] == "paper_order_cancelled" for event in outbox.pending())
    assert not store.connection.in_transaction
    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    broker.cancel(proposal.proposal_id, "owner")
    cancel_events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_cancelled"
    ]
    assert len(cancel_events) == 1
    store.close()



def test_guardian_close_enqueues_audit_intent_with_persisted_closed_state(
    tmp_path, costs, clock, make
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-close-outbox.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )

    broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")

    events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_closed"
    ]
    assert len(events) == 1
    assert events[0].event_id.startswith(f"paper-order-closed:{proposal.proposal_id}:")
    assert events[0].payload["proposal_hash"] == proposal.digest
    assert proposal.proposal_id not in store.load()["positions"]
    assert proposal.proposal_id not in broker.positions
    store.close()


def test_close_outbox_failure_rolls_back_position_and_realised_pnl(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-close-outbox-failure.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    original_enqueue = outbox.enqueue_in_transaction
    before_pnl = broker.realised_today

    def fail_close_enqueue(event_id, payload, **kwargs):
        if payload.get("type") == "paper_order_closed":
            raise RuntimeError("simulated close audit enqueue failure")
        return original_enqueue(event_id, payload, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_close_enqueue)
    with pytest.raises(RuntimeError, match="close audit enqueue failure"):
        broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")

    assert proposal.proposal_id in broker.positions
    assert broker.realised_today == before_pnl
    assert proposal.proposal_id in store.load()["positions"]
    assert not any(event.payload["type"] == "paper_order_closed" for event in outbox.pending())
    assert not store.connection.in_transaction

    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")
    close_events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_closed"
    ]
    assert len(close_events) == 1
    assert proposal.proposal_id not in store.load()["positions"]
    store.close()


def test_closed_audit_intent_survives_sqlite_reopen(tmp_path, costs, clock, make):
    path = tmp_path / "guardian-close-restart.db"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(path)
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    broker.close(proposal.proposal_id, proposal.entry_price + 1, "owner")
    store.close()

    reopened = SqliteStore(path)
    recovered_outbox = SqliteAuditOutbox(reopened.connection)
    events = [
        event for event in recovered_outbox.pending()
        if event.payload["type"] == "paper_order_closed"
    ]
    assert len(events) == 1
    assert events[0].payload["proposal_hash"] == proposal.digest
    assert reopened.load()["positions"] == {}
    reopened.close()



def test_trailing_stop_audit_intent_is_atomic_with_persisted_stop(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-stop-outbox.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    position = broker.positions[proposal.proposal_id]
    previous_stop = position.stop
    original_enqueue = outbox.enqueue_in_transaction

    def fail_stop_enqueue(event_id, payload, **kwargs):
        if payload.get("type") == "paper_order_stop_moved":
            raise RuntimeError("simulated stop audit enqueue failure")
        return original_enqueue(event_id, payload, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_stop_enqueue)
    with pytest.raises(RuntimeError, match="stop audit enqueue failure"):
        broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2)

    assert position.stop == previous_stop
    assert store.load()["positions"][proposal.proposal_id][2] == previous_stop
    assert not any(
        event.payload["type"] == "paper_order_stop_moved" for event in outbox.pending()
    )
    assert not store.connection.in_transaction

    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    new_stop = broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2)
    events = [
        event for event in outbox.pending() if event.payload["type"] == "paper_order_stop_moved"
    ]
    assert len(events) == 1
    assert events[0].payload["proposal_hash"] == proposal.digest
    assert events[0].payload["previous_stop"] == previous_stop
    assert events[0].payload["new_stop"] == new_stop
    assert store.load()["positions"][proposal.proposal_id][2] == new_stop
    store.close()


def test_trailing_stop_audit_intent_survives_sqlite_reopen(
    tmp_path, costs, clock, make
):
    path = tmp_path / "guardian-stop-restart.db"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(path)
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock))
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    new_stop = broker.trail_stop(proposal.proposal_id, proposal.entry_price + 10, 1, 2)
    store.close()

    reopened = SqliteStore(path)
    recovered_outbox = SqliteAuditOutbox(reopened.connection)
    events = [
        event for event in recovered_outbox.pending()
        if event.payload["type"] == "paper_order_stop_moved"
    ]
    assert len(events) == 1
    assert events[0].payload["new_stop"] == new_stop
    assert reopened.load()["positions"][proposal.proposal_id][2] == new_stop
    reopened.close()


def test_kill_switch_and_working_order_cancellation_are_atomic_with_audit(
    tmp_path, costs, clock, make, monkeypatch
):
    path = tmp_path / "guardian-kill-outbox.db"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(path)
    ledger = GuardianNonceLedger(connection=store.connection)
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    order = broker.submit(
        proposal, approval, GOOD, guardian_verdict=_guardian_verdict(proposal, clock)
    )
    original_enqueue = outbox.enqueue_in_transaction

    def fail_kill_enqueue(event_id, payload, **kwargs):
        if payload.get("type") == "paper_kill_switch_activated":
            raise SimulatedStoreInterruption("simulated kill audit enqueue interruption")
        return original_enqueue(event_id, payload, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_kill_enqueue)
    with pytest.raises(SimulatedStoreInterruption, match="kill audit enqueue interruption"):
        broker.kill("owner", "risk breach")

    assert broker.killed is True  # fail closed in-process after kill persistence failure
    assert order.state is OrderState.OPEN  # rolled-back order snapshot is restored
    broker.on_quote(
        proposal.instrument, proposal.entry_price - 0.1, proposal.entry_price,
        proposal.lots * proposal.lot_size,
    )
    assert order.filled == 0  # a latched kill prevents the restored order from filling
    saved = store.load()
    assert saved["killed"] is False
    assert saved["orders"][proposal.proposal_id][2] == OrderState.OPEN.value
    # The earlier submit intent is still pending; the failed kill intent must not be.
    assert [event.payload["type"] for event in outbox.pending()] == [
        "paper_order_submitted"
    ]
    assert not store.connection.in_transaction

    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    assert broker.kill("owner", "risk breach") == [proposal.proposal_id]
    assert broker.killed and order.state is OrderState.CANCELLED
    store.close()

    reopened = SqliteStore(path)
    recovered = reopened.load()
    recovered_outbox = SqliteAuditOutbox(reopened.connection)
    assert recovered["killed"] is True
    assert recovered["orders"][proposal.proposal_id][2] == OrderState.CANCELLED.value
    events = [
        event for event in recovered_outbox.pending()
        if event.payload["type"] == "paper_kill_switch_activated"
    ]
    assert len(events) == 1
    assert events[0].payload["cancelled_order_ids"] == [proposal.proposal_id]
    reopened.close()

def test_guardian_nonce_is_single_winner_across_concurrent_paper_brokers(
    tmp_path, costs, clock, make
):
    """Separate broker/store connections cannot both accept one Guardian nonce."""
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    path = tmp_path / "concurrent-guardian-paper.sqlite3"
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    key = b"paper-test-guardian-secret-key-material-32-bytes"

    def build_broker():
        store = SqliteStore(path)
        ledger = GuardianNonceLedger(connection=store.connection)
        verifier = GuardianVerdictVerifier(
            {"risk-guardian-primary": key}, clock=clock, max_age_seconds=60
        )
        return PaperBroker(
            2_000_000, costs, limits, clock=clock, store=store,
            guardian_verifier=verifier, guardian_nonce_ledger=ledger,
        )

    first = build_broker()
    second = build_broker()
    first_proposal, first_approval = make("concurrent-a", instrument="X")
    second_proposal, second_approval = make("concurrent-b", instrument="Y")
    nonce = "shared-concurrent-guardian-nonce-0001"
    first_verdict = _guardian_verdict(first_proposal, clock, nonce=nonce)
    second_verdict = _guardian_verdict(second_proposal, clock, nonce=nonce)
    barrier = Barrier(2)

    def submit(broker, proposal, approval, verdict):
        barrier.wait(timeout=5)
        try:
            broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
            return "accepted"
        except GateError as exc:
            if "already consumed" not in str(exc):
                raise
            return "rejected"

    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(
                lambda args: submit(*args),
                [
                    (first, first_proposal, first_approval, first_verdict),
                    (second, second_proposal, second_approval, second_verdict),
                ],
            ))

        assert outcomes.count("accepted") == 1
        assert outcomes.count("rejected") == 1
        persisted = first._store.load()
        assert len(persisted["orders"]) == 1
        assert first._guardian_nonce_ledger.contains(
            "risk-guardian-primary", nonce,
            persisted["orders"][next(iter(persisted["orders"]))][0]["proposal_id"]
            and (
                first_proposal.digest
                if first_proposal.proposal_id in persisted["orders"]
                else second_proposal.digest
            ),
        )
        assert not first._store.connection.in_transaction
        assert not second._store.connection.in_transaction
    finally:
        first._guardian_nonce_ledger.close()
        second._guardian_nonce_ledger.close()
        first._store.close()
        second._store.close()
