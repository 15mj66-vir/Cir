from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.contracts import (
    ApprovalDecision,
    ApprovalRecord,
    RiskDecision,
    Side,
    TradeProposal,
)
from akhand_arth.execution_coordinator import (
    ExecutionCoordinatorDenied,
    PaperExecutionCoordinator,
)
from akhand_arth.market_data_circuit_breaker import BreakerState
from akhand_arth.options_risk import RiskBudget
from akhand_arth.paper_execution import PaperExecutionEngine, SQLitePaperLedger

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def proposal(proposal_id="coord-001"):
    return TradeProposal(
        proposal_id=proposal_id,
        instrument="NIFTY-FUT",
        side=Side.BUY,
        entry_price=25000,
        stop_price=24900,
        lots=1,
        lot_size=25,
        estimated_loss=2500,
        strategy="test",
        strategy_version="1",
        expires_at=NOW + timedelta(minutes=2),
        execution_mode="paper",
    )


def approval(item):
    return ApprovalRecord(
        proposal_id=item.proposal_id,
        proposal_hash=item.digest,
        decision=ApprovalDecision.YES,
        approver="operator",
        approved_at=NOW,
    )


def risk():
    return RiskDecision(
        allowed=True,
        max_planned_loss=9000,
        estimated_loss=2500,
        quantity=1,
        units=25,
        reasons=[],
    )


def coordinator(engine, breaker=BreakerState.CLOSED, recovery=True):
    return PaperExecutionCoordinator(
        engine=engine,
        breaker_state_provider=lambda: breaker,
        recovery_ready_provider=lambda: recovery,
    )


def test_coordinator_samples_controls_and_submits(tmp_path):
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = coordinator(engine)
    fill = service.submit(
        proposal=proposal(),
        approval=approval(proposal()),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert len(engine.ledger.list_fills()) == 1
    assert service.last_decision is not None and service.last_decision.allowed


def test_coordinator_blocks_open_breaker_before_any_fill(tmp_path):
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = coordinator(engine, breaker=BreakerState.OPEN)
    item = proposal()
    with pytest.raises(ExecutionCoordinatorDenied, match="breaker is OPEN"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert engine.ledger.list_fills() == []


def test_coordinator_blocks_if_recovery_not_ready(tmp_path):
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = coordinator(engine, recovery=False)
    item = proposal()
    with pytest.raises(ExecutionCoordinatorDenied, match="recovery consistency"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert engine.ledger.list_fills() == []


def test_coordinator_serializes_duplicate_submissions(tmp_path):
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = coordinator(engine)
    item = proposal()

    def submit():
        try:
            service.submit(
                proposal=item,
                approval=approval(item),
                risk=risk(),
                checked_at=NOW + timedelta(seconds=1),
                risk_budget=RiskBudget(2_000_000),
            )
            return "filled"
        except Exception:
            return "denied"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(lambda _: submit(), range(2)))
    assert sorted(outcomes) == ["denied", "filled"]
    assert len(engine.ledger.list_fills()) == 1


def test_coordinator_rechecks_persisted_kill_switch(tmp_path):
    ledger = SQLitePaperLedger(tmp_path / "ledger.db")
    engine = PaperExecutionEngine(ledger=ledger)
    ledger.trip_kill_switch()
    service = coordinator(engine)
    item = proposal()
    with pytest.raises(ExecutionCoordinatorDenied, match="kill switch"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []


def test_versioned_snapshot_provider_allows_fresh_state(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    item = proposal("versioned-ok")
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=lambda: ExecutionStateSnapshot(
            breaker_state=BreakerState.CLOSED,
            breaker_version=4,
            recovery_ready=True,
            recovery_version=9,
            observed_at=NOW,
        ),
    )
    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(milliseconds=500),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated


def test_versioned_snapshot_provider_blocks_stale_state(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    item = proposal("versioned-stale")
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=lambda: ExecutionStateSnapshot(
            breaker_state=BreakerState.CLOSED,
            breaker_version=4,
            recovery_ready=True,
            recovery_version=9,
            observed_at=NOW - timedelta(seconds=5),
        ),
    )
    with pytest.raises(ExecutionCoordinatorDenied, match="snapshot is stale"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW,
            risk_budget=RiskBudget(2_000_000),
        )
    assert engine.ledger.list_fills() == []


def test_coordinator_can_use_durable_sqlite_state_provider(tmp_path):
    from akhand_arth.execution_state_snapshot import SQLiteExecutionStateProvider
    from akhand_arth.market_data_circuit_breaker import (
        BreakerSnapshot,
        SQLiteCircuitBreakerStore,
    )
    from akhand_arth.protective_checkpoint import SQLiteProtectiveCheckpoint

    database = tmp_path / "all-safety.db"
    breaker_store = SQLiteCircuitBreakerStore(database)
    checkpoint_store = SQLiteProtectiveCheckpoint(database)
    breaker_store.save(BreakerSnapshot(BreakerState.CLOSED, "healthy", NOW))
    checkpoint_store.record(checked_at=NOW, outcome="OK")
    checkpoint_store.record(checked_at=NOW + timedelta(seconds=1), outcome="OK")
    provider = SQLiteExecutionStateProvider(
        breaker_store=breaker_store,
        checkpoint_store=checkpoint_store,
        clock=lambda: NOW + timedelta(seconds=1),
    )
    item = proposal("durable-provider")
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(database))
    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=provider,
    )
    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert service.last_decision is not None and service.last_decision.allowed


def test_coordinator_uses_durable_lease_and_fencing(tmp_path):
    from datetime import timedelta

    from akhand_arth.execution_lease import SQLiteExecutionLease

    database = tmp_path / "coordinated.db"
    ledger = SQLitePaperLedger(database)
    engine = PaperExecutionEngine(ledger=ledger)
    item = proposal("leased-proposal")
    service = PaperExecutionCoordinator(
        engine=engine,
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        execution_lease=SQLiteExecutionLease(database),
        coordinator_id="paper-coordinator-A",
        lease_ttl=timedelta(seconds=5),
    )
    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert len(ledger.list_fills()) == 1


def test_coordinator_requires_durable_ledger_for_lease(tmp_path):
    from akhand_arth.execution_lease import SQLiteExecutionLease

    with pytest.raises(ValueError, match="durable paper ledger"):
        PaperExecutionCoordinator(
            engine=PaperExecutionEngine(),
            breaker_state_provider=lambda: BreakerState.CLOSED,
            recovery_ready_provider=lambda: True,
            execution_lease=SQLiteExecutionLease(tmp_path / "shared.db"),
            coordinator_id="paper-coordinator-A",
        )


def test_versioned_snapshot_provider_blocks_regressing_versions(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    snapshots = iter(
        [
            ExecutionStateSnapshot(
                breaker_state=BreakerState.CLOSED,
                breaker_version=5,
                recovery_ready=True,
                recovery_version=8,
                observed_at=NOW,
            ),
            ExecutionStateSnapshot(
                breaker_state=BreakerState.CLOSED,
                breaker_version=4,
                recovery_ready=True,
                recovery_version=8,
                observed_at=NOW + timedelta(seconds=1),
            ),
        ]
    )
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=lambda: next(snapshots),
    )
    first = proposal("versioned-first")
    service.submit(
        proposal=first,
        approval=approval(first),
        risk=risk(),
        checked_at=NOW + timedelta(milliseconds=500),
        risk_budget=RiskBudget(2_000_000),
    )
    second = proposal("versioned-regression")
    with pytest.raises(ExecutionCoordinatorDenied, match="version regressed"):
        service.submit(
            proposal=second,
            approval=approval(second),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1, milliseconds=500),
            risk_budget=RiskBudget(2_000_000),
        )
    assert len(engine.ledger.list_fills()) == 1


def test_versioned_snapshot_provider_blocks_future_state(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    item = proposal("versioned-future")
    engine = PaperExecutionEngine(ledger=SQLitePaperLedger(tmp_path / "ledger.db"))
    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=lambda: ExecutionStateSnapshot(
            breaker_state=BreakerState.CLOSED,
            breaker_version=1,
            recovery_ready=True,
            recovery_version=1,
            observed_at=NOW + timedelta(seconds=1),
        ),
    )
    with pytest.raises(ExecutionCoordinatorDenied, match="snapshot is from the future"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW,
            risk_budget=RiskBudget(2_000_000),
        )
    assert engine.ledger.list_fills() == []


def test_durable_lease_is_released_after_guard_denial(tmp_path):
    from datetime import timedelta

    from akhand_arth.execution_lease import SQLiteExecutionLease

    database = tmp_path / "guard-denial-release.db"
    ledger = SQLitePaperLedger(database)
    lease_store = SQLiteExecutionLease(database)
    blocked_engine = PaperExecutionEngine(ledger=ledger)
    blocked = PaperExecutionCoordinator(
        engine=blocked_engine,
        breaker_state_provider=lambda: BreakerState.OPEN,
        recovery_ready_provider=lambda: True,
        execution_lease=lease_store,
        coordinator_id="coordinator-blocked",
        lease_ttl=timedelta(seconds=5),
    )
    item = proposal("denied-then-retry")
    with pytest.raises(ExecutionCoordinatorDenied, match="breaker is OPEN"):
        blocked.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert lease_store.current() is None

    allowed = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        execution_lease=lease_store,
        coordinator_id="coordinator-allowed",
        lease_ttl=timedelta(seconds=5),
    )
    fill = allowed.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert len(ledger.list_fills()) == 1


def test_kill_switch_trip_during_snapshot_collection_blocks_final_ledger_commit(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot
    from akhand_arth.paper_execution import PaperExecutionError

    database = tmp_path / "kill-switch-race.db"
    ledger = SQLitePaperLedger(database)
    engine = PaperExecutionEngine(ledger=ledger)
    item = proposal("kill-switch-race")

    def snapshot_after_trip():
        # Simulate an independent operator/process tripping the persisted switch
        # after the coordinator's initial read but before its final ledger write.
        ledger.trip_kill_switch()
        return ExecutionStateSnapshot(
            breaker_state=BreakerState.CLOSED,
            breaker_version=1,
            recovery_ready=True,
            recovery_version=1,
            observed_at=NOW,
        )

    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=snapshot_after_trip,
    )
    with pytest.raises(PaperExecutionError, match="kill switch is tripped"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.kill_switch.value == "tripped"
    assert ledger.list_fills() == []


def test_second_coordinator_cannot_submit_while_shared_lease_is_held(tmp_path):
    from datetime import timedelta

    from akhand_arth.execution_lease import ExecutionLeaseDenied, SQLiteExecutionLease

    database = tmp_path / "two-coordinator-lease.db"
    ledger = SQLitePaperLedger(database)
    engine = PaperExecutionEngine(ledger=ledger)
    lease_store_a = SQLiteExecutionLease(database)
    lease_store_b = SQLiteExecutionLease(database)
    held = lease_store_a.acquire(
        owner_id="coordinator-A",
        now=NOW,
        ttl=timedelta(seconds=30),
    )
    service_b = PaperExecutionCoordinator(
        engine=engine,
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        execution_lease=lease_store_b,
        coordinator_id="coordinator-B",
        lease_ttl=timedelta(seconds=5),
    )
    item = proposal("blocked-by-other-coordinator")
    with pytest.raises(ExecutionLeaseDenied, match="another coordinator"):
        service_b.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []
    assert lease_store_b.current() == held


def test_lease_is_released_when_snapshot_provider_raises(tmp_path):
    from datetime import timedelta

    from akhand_arth.execution_lease import SQLiteExecutionLease
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    database = tmp_path / "provider-crash.db"
    ledger = SQLitePaperLedger(database)
    lease_store = SQLiteExecutionLease(database)
    engine = PaperExecutionEngine(ledger=ledger)
    calls = 0

    def unstable_provider():
        nonlocal calls
        calls += 1
        if calls == 1:
            raise RuntimeError("simulated snapshot service failure")
        return ExecutionStateSnapshot(
            breaker_state=BreakerState.CLOSED,
            breaker_version=1,
            recovery_ready=True,
            recovery_version=1,
            observed_at=NOW,
        )

    service = PaperExecutionCoordinator(
        engine=engine,
        state_snapshot_provider=unstable_provider,
        execution_lease=lease_store,
        coordinator_id="recovery-coordinator",
        lease_ttl=timedelta(seconds=5),
    )
    item = proposal("provider-crash-retry")
    with pytest.raises(RuntimeError, match="simulated snapshot service failure"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert lease_store.current() is None

    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert len(ledger.list_fills()) == 1


def test_invalid_future_snapshot_does_not_poison_version_baseline(tmp_path):
    from akhand_arth.execution_state_snapshot import ExecutionStateSnapshot

    snapshots = iter(
        [
            ExecutionStateSnapshot(
                breaker_state=BreakerState.CLOSED,
                breaker_version=999,
                recovery_ready=True,
                recovery_version=999,
                observed_at=NOW + timedelta(hours=1),
            ),
            ExecutionStateSnapshot(
                breaker_state=BreakerState.CLOSED,
                breaker_version=1,
                recovery_ready=True,
                recovery_version=1,
                observed_at=NOW + timedelta(seconds=1),
            ),
        ]
    )
    ledger = SQLitePaperLedger(tmp_path / "snapshot-recovery.db")
    service = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        state_snapshot_provider=lambda: next(snapshots),
    )
    item = proposal("future-snapshot-recovery")
    with pytest.raises(ExecutionCoordinatorDenied, match="snapshot is from the future"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW,
            risk_budget=RiskBudget(2_000_000),
        )
    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=2),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert len(ledger.list_fills()) == 1


@pytest.mark.parametrize(
    ("risk_decision", "expected"),
    [
        (
            RiskDecision(
                allowed=False,
                max_planned_loss=9000,
                estimated_loss=2500,
                quantity=1,
                units=25,
                reasons=["independent risk veto"],
            ),
            "independent risk veto",
        ),
        (
            RiskDecision(
                allowed=True,
                max_planned_loss=9000,
                estimated_loss=2500,
                quantity=2,
                units=50,
                reasons=[],
            ),
            "quantity does not match",
        ),
        (
            RiskDecision(
                allowed=True,
                max_planned_loss=2000,
                estimated_loss=2500,
                quantity=1,
                units=25,
                reasons=[],
            ),
            "maximum",
        ),
    ],
)
def test_coordinator_fail_closed_risk_variants_leave_ledger_empty(
    tmp_path, risk_decision, expected
):
    ledger = SQLitePaperLedger(tmp_path / f"risk-{expected.replace(' ', '-')}.db")
    service = coordinator(PaperExecutionEngine(ledger=ledger))
    item = proposal(f"risk-denial-{expected.replace(' ', '-')}")
    with pytest.raises(ExecutionCoordinatorDenied, match=expected):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk_decision,
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []


def test_duplicate_proposal_is_rejected_after_coordinator_process_restart(tmp_path):
    from akhand_arth.paper_execution import PaperExecutionError

    database = tmp_path / "coordinator-restart-idempotency.db"
    first_ledger = SQLitePaperLedger(database)
    first_service = coordinator(PaperExecutionEngine(ledger=first_ledger))
    item = proposal("restart-duplicate")
    signed_off = approval(item)
    first = first_service.submit(
        proposal=item,
        approval=signed_off,
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert first.simulated

    # Recreate both coordinator and ledger as if the process restarted.
    restarted_ledger = SQLitePaperLedger(database)
    restarted_service = coordinator(PaperExecutionEngine(ledger=restarted_ledger))
    with pytest.raises(PaperExecutionError, match="already been consumed"):
        restarted_service.submit(
            proposal=item,
            approval=signed_off,
            risk=risk(),
            checked_at=NOW + timedelta(seconds=2),
            risk_budget=RiskBudget(2_000_000),
        )
    assert len(restarted_ledger.list_fills()) == 1


def test_coordinator_audits_authorization_and_paper_fill(tmp_path):
    from akhand_arth.execution_audit import SQLiteExecutionAudit

    database = tmp_path / "coordinator-audit.db"
    audit = SQLiteExecutionAudit(database)
    ledger = SQLitePaperLedger(database)
    item = proposal("audited-fill")
    service = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        audit_store=audit,
    )
    fill = service.submit(
        proposal=item,
        approval=approval(item),
        risk=risk(),
        checked_at=NOW + timedelta(seconds=1),
        risk_budget=RiskBudget(2_000_000),
    )
    assert fill.simulated
    assert audit.verify()
    events = audit.list_events()
    assert [event["event_type"] for event in events] == [
        "execution_authorized",
        "paper_fill_recorded",
    ]
    assert events[0]["payload"]["proposal_hash"] == item.digest
    assert events[0]["payload"]["approver"] == "operator"
    assert events[1]["payload"]["simulated"] is True


def test_coordinator_audits_risk_guard_denial_without_fill(tmp_path):
    from akhand_arth.execution_audit import SQLiteExecutionAudit

    database = tmp_path / "denied-audit.db"
    audit = SQLiteExecutionAudit(database)
    ledger = SQLitePaperLedger(database)
    item = proposal("audited-denial")
    denied_risk = RiskDecision(
        allowed=False,
        max_planned_loss=0,
        estimated_loss=2500,
        quantity=0,
        units=0,
        reasons=["independent risk veto"],
    )
    service = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        audit_store=audit,
    )
    with pytest.raises(ExecutionCoordinatorDenied, match="independent risk veto"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=denied_risk,
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []
    assert audit.verify()
    events = audit.list_events()
    assert len(events) == 1
    assert events[0]["event_type"] == "execution_denied"
    assert "independent risk veto" in events[0]["payload"]["reasons"]


def test_audit_store_failure_fails_closed_before_paper_fill(tmp_path):
    class BrokenAudit:
        database_path = str(tmp_path / "audit-failure.db")

        def append(self, **kwargs):
            raise OSError("audit database unavailable")

    ledger = SQLitePaperLedger(tmp_path / "audit-failure.db")
    item = proposal("audit-failure")
    service = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        audit_store=BrokenAudit(),
    )
    with pytest.raises(OSError, match="audit database unavailable"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []


def test_fill_and_fill_audit_event_roll_back_together(tmp_path):
    import sqlite3

    from akhand_arth.execution_audit import SQLiteExecutionAudit
    from akhand_arth.paper_execution import PaperExecutionError

    database = tmp_path / "atomic-fill-audit.db"
    audit = SQLiteExecutionAudit(database)
    ledger = SQLitePaperLedger(database)
    with sqlite3.connect(database) as db:
        db.execute("""
            CREATE TRIGGER reject_fill_audit
            BEFORE INSERT ON execution_audit_events
            WHEN NEW.event_type = 'paper_fill_recorded'
            BEGIN
                SELECT RAISE(ABORT, 'simulated audit storage failure');
            END
        """)
    item = proposal("atomic-fill-audit")
    service = PaperExecutionCoordinator(
        engine=PaperExecutionEngine(ledger=ledger),
        breaker_state_provider=lambda: BreakerState.CLOSED,
        recovery_ready_provider=lambda: True,
        audit_store=audit,
    )
    with pytest.raises(PaperExecutionError, match="ledger integrity failure"):
        service.submit(
            proposal=item,
            approval=approval(item),
            risk=risk(),
            checked_at=NOW + timedelta(seconds=1),
            risk_budget=RiskBudget(2_000_000),
        )
    assert ledger.list_fills() == []
    events = audit.list_events()
    assert [event["event_type"] for event in events] == ["execution_authorized"]
    assert audit.verify()


def test_audit_requires_durable_file_backed_ledger(tmp_path):
    from akhand_arth.execution_audit import SQLiteExecutionAudit

    audit_db = tmp_path / "audit.db"
    audit = SQLiteExecutionAudit(audit_db)
    with pytest.raises(ValueError, match="durable paper ledger"):
        PaperExecutionCoordinator(
            engine=PaperExecutionEngine(),
            breaker_state_provider=lambda: BreakerState.CLOSED,
            recovery_ready_provider=lambda: True,
            audit_store=audit,
        )
    with pytest.raises(ValueError, match="file-backed database"):
        PaperExecutionCoordinator(
            engine=PaperExecutionEngine(ledger=SQLitePaperLedger(":memory:")),
            breaker_state_provider=lambda: BreakerState.CLOSED,
            recovery_ready_provider=lambda: True,
            audit_store=audit,
        )


def test_audit_and_ledger_must_share_exact_database_path(tmp_path):
    from akhand_arth.execution_audit import SQLiteExecutionAudit

    audit = SQLiteExecutionAudit(tmp_path / "audit.db")
    ledger = SQLitePaperLedger(tmp_path / "ledger.db")
    with pytest.raises(ValueError, match="must share one database"):
        PaperExecutionCoordinator(
            engine=PaperExecutionEngine(ledger=ledger),
            breaker_state_provider=lambda: BreakerState.CLOSED,
            recovery_ready_provider=lambda: True,
            audit_store=audit,
        )
