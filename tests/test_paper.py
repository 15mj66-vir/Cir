import json
from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.audit import AuditLog
from akhand_arth.cli import demo, main
from akhand_arth.contracts import ApprovalDecision, Side
from akhand_arth.data_quality import QualityReport
from akhand_arth.guardian_nonce_ledger import GuardianNonceLedger
from akhand_arth.guardian_verifier import GuardianVerdictVerifier, sign_guardian_payload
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



def test_guardian_order_remains_idempotent_if_audit_sink_fails_after_commit(
    tmp_path, costs, clock, make, monkeypatch
):
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = _guarded_broker(tmp_path, costs, clock, limits)
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock)

    def fail_audit(*_args, **_kwargs):
        raise OSError("simulated audit sink outage")

    monkeypatch.setattr(broker.audit, "record", fail_audit)
    with pytest.raises(OSError, match="audit sink outage"):
        broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)

    # SQLite COMMIT already succeeded: in-memory state must match durable state.
    assert broker.orders[proposal.proposal_id].proposal.digest == proposal.digest
    restarted = _guarded_broker(tmp_path, costs, clock, limits)
    assert restarted.orders[proposal.proposal_id].proposal.digest == proposal.digest
    with pytest.raises(GateError, match="already consumed"):
        other, other_approval = make("p2", instrument="Y")
        replay = _guardian_verdict(other, clock, nonce=verdict["nonce"])
        restarted.submit(other, other_approval, GOOD, guardian_verdict=replay)



def test_paper_submit_enqueues_audit_atomically_and_drains_idempotently(
    tmp_path, costs, clock, make
):
    from akhand_arth.audit_outbox import SqliteAuditOutbox

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "paper-outbox.db")
    outbox = SqliteAuditOutbox(store.connection)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store, audit_outbox=outbox
    )
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    assert order.key == proposal.proposal_id
    assert outbox.pending_count() == 1
    assert broker.audit.entries == []
    assert broker.drain_audit_outbox() == 1
    assert outbox.pending_count() == 0
    assert broker.audit.entries[0]["event_id"] == f"paper:submitted:{order.key}"
    assert broker.drain_audit_outbox() == 0


def test_audit_record_once_deduplicates_after_sink_append_before_ack(tmp_path, costs, clock, make):
    from akhand_arth.audit_outbox import SqliteAuditOutbox

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "paper-outbox-retry.db")
    outbox = SqliteAuditOutbox(store.connection)
    audit = AuditLog(tmp_path / "paper-audit.jsonl")
    broker = PaperBroker(
        2_000_000, costs, limits, audit=audit, clock=clock, store=store, audit_outbox=outbox
    )
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD)
    claimed = outbox.claim()
    assert len(claimed) == 1
    item = claimed[0]
    event = item["event"]
    assert audit.record_once(
        item["event_id"], event["action"], event["entity"],
        event.get("actor", "system"), **event.get("detail", {}),
    )
    outbox.release(
        item["event_id"], item["lease_token"], "simulated crash before ack"
    )
    assert broker.drain_audit_outbox() == 1
    assert len(audit.entries) == 1
    assert AuditLog(tmp_path / "paper-audit.jsonl").verify()



def test_guardian_nonce_order_and_audit_intent_share_one_transaction(
    tmp_path, costs, clock, make
):
    from akhand_arth.audit_outbox import SqliteAuditOutbox

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-outbox.db")
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    ledger = GuardianNonceLedger(connection=store.connection)
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock, nonce="guardian-outbox-nonce-0001")
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert order.key == proposal.proposal_id
    assert ledger.contains("risk-guardian-primary", verdict["nonce"], proposal.digest)
    assert outbox.pending_count() == 1
    assert broker.drain_audit_outbox() == 1
    assert broker.audit.entries[0]["detail"]["guardian_id"] == "risk-guardian-primary"



def test_outbox_failure_rolls_back_guardian_nonce_and_paper_order(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError, SqliteAuditOutbox

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "guardian-outbox-rollback.db")
    outbox = SqliteAuditOutbox(store.connection)
    key = b"paper-test-guardian-secret-key-material-32-bytes"
    ledger = GuardianNonceLedger(connection=store.connection)
    verifier = GuardianVerdictVerifier({"risk-guardian-primary": key}, clock=clock)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        guardian_verifier=verifier, guardian_nonce_ledger=ledger, audit_outbox=outbox,
    )
    proposal, approval = make()
    verdict = _guardian_verdict(proposal, clock, nonce="guardian-outbox-rollback-0001")

    def fail_enqueue(*_args, **_kwargs):
        raise AuditOutboxError("simulated outbox write failure")

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_enqueue)
    with pytest.raises(GateError, match="durable audit enqueue failed"):
        broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert not broker.orders
    assert not ledger.contains("risk-guardian-primary", verdict["nonce"], proposal.digest)
    saved = store.load()
    assert saved is None or saved["orders"] == {}
    assert outbox.pending_count() == 0

    monkeypatch.undo()
    order = broker.submit(proposal, approval, GOOD, guardian_verdict=verdict)
    assert order.key == proposal.proposal_id
    assert ledger.contains("risk-guardian-primary", verdict["nonce"], proposal.digest)
    assert outbox.pending_count() == 1


def _outbox_broker(tmp_path, costs, clock, *, audit=None):
    from akhand_arth.audit_outbox import SqliteAuditOutbox

    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    store = SqliteStore(tmp_path / "paper-lifecycle.db")
    outbox = SqliteAuditOutbox(store.connection)
    broker = PaperBroker(
        2_000_000, costs, limits, audit=audit, clock=clock, store=store,
        audit_outbox=outbox,
    )
    return broker, store, outbox


def test_fill_partial_fill_cancel_and_close_enqueue_durable_lifecycle_events(
    tmp_path, costs, clock, make
):
    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    assert broker.drain_audit_outbox() == 1

    broker.on_quote("X", 99.9, 100, 120)
    assert order.state is OrderState.PARTIAL and order.filled == 100
    assert outbox.pending_count() == 1
    assert broker.drain_audit_outbox() == 1
    assert broker.audit.entries[-1]["action"] == "fill"
    assert broker.audit.entries[-1]["detail"]["units"] == 100

    broker.cancel(order.key, "owner")
    assert order.state is OrderState.CANCELLED
    assert outbox.pending_count() == 1
    assert broker.drain_audit_outbox() == 1
    assert broker.audit.entries[-1]["action"] == "cancelled"

    # A fresh order exercises close after a durable fill.
    second, second_approval = make("p2", instrument="Y")
    second_order = broker.submit(second, second_approval, GOOD)
    broker.drain_audit_outbox()
    broker.on_quote("Y", 99.9, 100, 100)
    assert second_order.filled == 100
    broker.drain_audit_outbox()
    broker.close(second_order.key, 101, "owner")
    assert second_order.key not in broker.positions
    assert outbox.pending_count() == 2  # cancellation of remainder + close
    assert broker.drain_audit_outbox() == 2
    assert [entry["action"] for entry in broker.audit.entries[-2:]] == [
        "cancelled", "closed"
    ]
    # The first partially filled order was cancelled but its filled position remains open.
    saved_positions = store.load()["positions"]
    assert set(saved_positions) == {"p1"}
    assert second_order.key not in saved_positions


def test_fill_outbox_failure_rolls_back_order_and_position_in_memory_and_sqlite(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError

    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.drain_audit_outbox()

    def fail_enqueue(*_args, **_kwargs):
        raise AuditOutboxError("simulated fill audit failure")

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_enqueue)
    with pytest.raises(GateError, match="durable fill audit transaction failed"):
        broker.on_quote("X", 99.9, 100, 120)
    assert order.filled == 0 and order.state is OrderState.OPEN
    assert "p1" not in broker.positions
    saved = store.load()
    assert saved["orders"]["p1"][3] == 0
    assert saved["positions"] == {}

def test_kill_and_resume_enqueue_ordered_durable_lifecycle_events(
    tmp_path, costs, clock, make
):
    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.drain_audit_outbox()

    assert broker.kill("owner", "operator request") == [order.key]
    assert broker.killed and order.state is OrderState.CANCELLED
    saved = store.load()
    assert saved["killed"] is True
    assert saved["orders"][order.key][2] == OrderState.CANCELLED.value
    assert outbox.pending_count() == 2
    assert broker.drain_audit_outbox() == 2
    assert [entry["action"] for entry in broker.audit.entries[-2:]] == [
        "kill", "cancelled"
    ]

    broker.resume("owner")
    assert not broker.killed and store.load()["killed"] is False
    assert outbox.pending_count() == 1
    assert broker.drain_audit_outbox() == 1
    assert broker.audit.entries[-1]["action"] == "resume"


def test_kill_outbox_failure_keeps_switch_latched_and_working_order(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError

    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.drain_audit_outbox()

    def fail_kill(event, **_kwargs):
        if event["action"] == "kill":
            raise AuditOutboxError("simulated kill audit failure")
        return original_enqueue(event, **_kwargs)

    original_enqueue = outbox.enqueue_in_transaction
    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_kill)
    with pytest.raises(GateError, match="durable kill audit transaction failed"):
        broker.kill("owner", "operator request")

    # The failed SQLite transaction leaves the persisted order working, but the
    # process must remain fail-closed and reject every subsequent submission.
    assert broker.killed
    assert order.state is OrderState.OPEN
    broker.on_quote("X", 99.9, 100, 100)
    assert order.state is OrderState.OPEN and order.filled == 0
    saved = store.load()
    assert saved["killed"] is False
    assert saved["orders"][order.key][2] == OrderState.OPEN.value
    assert outbox.pending_count() == 0

    blocked, blocked_approval = make("p2", instrument="Y")
    with pytest.raises(GateError, match="kill switch is on"):
        broker.submit(blocked, blocked_approval, GOOD)


def test_reconciliation_mismatch_durably_records_protective_kill(
    tmp_path, costs, clock, make
):
    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.drain_audit_outbox()
    broker.on_quote("X", 99.9, 100, 100)
    broker.drain_audit_outbox()

    assert broker.reconcile({"X": 200}) == ["X"]
    assert broker.killed
    assert store.load()["killed"] is True
    # Kill also durably cancels the unfilled remainder of this partial order.
    assert order.state is OrderState.CANCELLED and order.filled == 100
    assert outbox.pending_count() == 3
    assert broker.drain_audit_outbox() == 3
    assert [entry["action"] for entry in broker.audit.entries[-3:]] == [
        "kill", "cancelled", "reconciled"
    ]

def test_pending_kill_lifecycle_events_survive_sqlite_reopen(
    tmp_path, costs, clock, make
):
    from akhand_arth.audit_outbox import SqliteAuditOutbox

    path = tmp_path / "paper-lifecycle.db"
    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    assert broker.kill("owner", "restart recovery test") == [order.key]
    assert outbox.pending_count() == 3
    store.close()

    reopened = SqliteStore(path)
    reopened_outbox = SqliteAuditOutbox(reopened.connection)
    audit = AuditLog(tmp_path / "recovered-audit.jsonl")
    recovered = PaperBroker(
        2_000_000, costs, broker.limits, audit=audit, clock=clock,
        store=reopened, audit_outbox=reopened_outbox,
    )
    assert recovered.killed
    assert recovered.orders[order.key].state is OrderState.CANCELLED
    assert reopened_outbox.pending_count() == 3
    assert recovered.drain_audit_outbox() == 3
    assert [entry["action"] for entry in audit.entries] == [
        "submitted", "kill", "cancelled"
    ]
    assert audit.verify()
    assert reopened_outbox.pending_count() == 0

def test_partial_fill_pending_audit_and_emergency_latch_survive_full_restart(
    tmp_path, costs, clock, make
):
    from akhand_arth.audit_outbox import SqliteAuditOutbox
    from akhand_arth.emergency_kill_latch import EmergencyKillLatch

    store_path = tmp_path / "partial-restart.db"
    latch_path = tmp_path / "partial-restart-kill.db"
    audit_path = tmp_path / "partial-restart-audit.jsonl"
    store = SqliteStore(store_path)
    outbox = SqliteAuditOutbox(store.connection)
    latch = EmergencyKillLatch(latch_path)
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    audit = AuditLog(audit_path)
    broker = PaperBroker(
        2_000_000, costs, limits, audit=audit, clock=clock, store=store,
        audit_outbox=outbox, emergency_kill_latch=latch,
    )
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.on_quote("X", 99.9, 100, 120)
    assert order.state is OrderState.PARTIAL
    assert order.filled == 100
    assert broker.positions[order.key].units == 100
    assert outbox.pending_count() == 2

    # The independent latch is tripped and SQLite records cancellation of the
    # unfilled remainder while preserving the already-filled position.
    assert broker.kill("owner", "restart partial-fill safety test") == [order.key]
    assert broker.killed and latch.tripped
    assert outbox.pending_count() == 4
    store.close()
    latch.close()

    reopened_store = SqliteStore(store_path)
    reopened_outbox = SqliteAuditOutbox(reopened_store.connection)
    reopened_latch = EmergencyKillLatch(latch_path)
    recovered_audit = AuditLog(audit_path)
    recovered = PaperBroker(
        2_000_000, costs, limits, audit=recovered_audit, clock=clock,
        store=reopened_store, audit_outbox=reopened_outbox,
        emergency_kill_latch=reopened_latch,
    )

    restored = recovered.orders[order.key]
    assert recovered.killed and reopened_latch.tripped
    assert restored.state is OrderState.CANCELLED
    assert restored.filled == 100
    assert recovered.positions[order.key].units == 100
    assert reopened_outbox.pending_count() == 4

    assert recovered.drain_audit_outbox() == 4
    assert reopened_outbox.pending_count() == 0
    assert [entry["action"] for entry in recovered_audit.entries] == [
        "submitted", "fill", "kill", "cancelled"
    ]
    assert recovered_audit.verify()
    assert recovered.drain_audit_outbox() == 0
    assert len(recovered_audit.entries) == 4

    reopened_store.close()
    reopened_latch.close()


def test_resume_outbox_failure_keeps_kill_switch_durable(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError

    broker, store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD)
    broker.kill("owner", "safety test")
    broker.drain_audit_outbox()
    assert broker.killed and store.load()["killed"] is True

    original_enqueue = outbox.enqueue_in_transaction

    def fail_resume(event, **kwargs):
        if event["action"] == "resume":
            raise AuditOutboxError("simulated resume audit failure")
        return original_enqueue(event, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_resume)
    with pytest.raises(GateError, match="durable resume audit transaction failed"):
        broker.resume("owner")
    assert broker.killed
    assert store.load()["killed"] is True
    assert outbox.pending_count() == 0

    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    broker.resume("owner")
    assert not broker.killed
    assert store.load()["killed"] is False
    assert outbox.pending_count() == 1

def test_emergency_kill_latch_survives_audit_failure_and_process_restart(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError, SqliteAuditOutbox
    from akhand_arth.emergency_kill_latch import EmergencyKillLatch

    store = SqliteStore(tmp_path / "paper-with-emergency-latch.db")
    outbox = SqliteAuditOutbox(store.connection)
    latch_path = tmp_path / "independent-emergency-latch.db"
    latch = EmergencyKillLatch(latch_path)
    limits = PortfolioLimits(max_open_risk=10_000, max_open_trades=3, max_daily_loss=5_000)
    broker = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        audit_outbox=outbox, emergency_kill_latch=latch,
    )
    proposal, approval = make()
    order = broker.submit(proposal, approval, GOOD)
    broker.drain_audit_outbox()

    original_enqueue = outbox.enqueue_in_transaction
    def fail_kill(event, **kwargs):
        if event["action"] == "kill":
            raise AuditOutboxError("simulated paper audit outage")
        return original_enqueue(event, **kwargs)

    monkeypatch.setattr(outbox, "enqueue_in_transaction", fail_kill)
    with pytest.raises(GateError, match="durable kill audit transaction failed"):
        broker.kill("owner", "operator emergency")

    assert broker.killed and latch.tripped
    assert order.state is OrderState.OPEN
    latch.close()

    reopened_latch = EmergencyKillLatch(latch_path)
    restarted = PaperBroker(
        2_000_000, costs, limits, clock=clock, store=store,
        audit_outbox=outbox, emergency_kill_latch=reopened_latch,
    )
    assert restarted.killed
    restarted.on_quote("X", 99.9, 100, 100)
    assert restarted.orders[order.key].filled == 0
    assert restarted.orders[order.key].state is OrderState.OPEN

    # Only an explicit, successfully persisted resume may clear the latch.
    monkeypatch.setattr(outbox, "enqueue_in_transaction", original_enqueue)
    restarted.resume("owner")
    assert not restarted.killed and not reopened_latch.tripped
    reopened_latch.close()


def test_sink_append_then_stale_ack_retries_without_duplicate_or_release(
    tmp_path, costs, clock, make, monkeypatch
):
    from akhand_arth.audit_outbox import AuditOutboxError

    broker, _store, outbox = _outbox_broker(tmp_path, costs, clock)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD)

    original_claim = outbox.claim
    original_ack = outbox.acknowledge
    original_release = outbox.release
    base = datetime.now(UTC)
    claim_calls = 0
    release_calls = []

    def advancing_claim(*, limit=100, now=None, lease=timedelta(seconds=30)):
        nonlocal claim_calls
        claim_calls += 1
        return original_claim(
            limit=limit, now=base + timedelta(minutes=claim_calls), lease=lease
        )

    def fail_first_ack(*args, **kwargs):
        if not hasattr(fail_first_ack, "failed"):
            fail_first_ack.failed = True
            raise AuditOutboxError("simulated stale acknowledgement")
        return original_ack(*args, **kwargs)

    def track_release(*args, **kwargs):
        release_calls.append(args)
        return original_release(*args, **kwargs)

    monkeypatch.setattr(outbox, "claim", advancing_claim)
    monkeypatch.setattr(outbox, "acknowledge", fail_first_ack)
    monkeypatch.setattr(outbox, "release", track_release)

    with pytest.raises(AuditOutboxError, match="stale acknowledgement"):
        broker.drain_audit_outbox(limit=1)

    assert len(broker.audit.entries) == 1
    assert outbox.pending_count() == 1
    assert release_calls == []

    monkeypatch.setattr(outbox, "acknowledge", original_ack)
    assert broker.drain_audit_outbox(limit=1) == 1
    assert len(broker.audit.entries) == 1
    assert outbox.pending_count() == 0
    assert release_calls == []


def test_restart_audit_mismatch_latches_paper_broker_closed(
    tmp_path, costs, clock, make
):
    audit_path = tmp_path / "restart-audit.jsonl"
    audit = AuditLog(audit_path)
    broker, store, outbox = _outbox_broker(tmp_path, costs, clock, audit=audit)
    proposal, approval = make()
    broker.submit(proposal, approval, GOOD)
    assert broker.drain_audit_outbox() == 1
    assert outbox.pending_count() == 0
    assert audit.verify()

    # Simulate loss of a previously acknowledged audit sink record.
    audit_path.unlink()
    recovered_audit = AuditLog(audit_path)
    recovered = PaperBroker(
        2_000_000, costs, broker.limits, audit=recovered_audit, clock=clock,
        store=store, audit_outbox=outbox,
    )

    assert recovered.killed
    assert recovered._startup_audit_report["status"] == "mismatch"
    assert store.load()["killed"] is True
    next_proposal, next_approval = make("p2", instrument="Y")
    with pytest.raises(GateError, match="kill switch is on"):
        recovered.submit(next_proposal, next_approval, GOOD)
