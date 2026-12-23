from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.execution_lease import (
    ExecutionLeaseDenied,
    SQLiteExecutionLease,
)
from akhand_arth.paper_execution import (
    PaperExecutionError,
    PaperFill,
    SQLitePaperLedger,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def test_lease_denies_second_owner_until_release_or_expiry(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    first = store.acquire(owner_id="coordinator-A", now=NOW, ttl=timedelta(seconds=5))
    with pytest.raises(ExecutionLeaseDenied, match="another coordinator"):
        store.acquire(
            owner_id="coordinator-B",
            now=NOW + timedelta(seconds=1),
            ttl=timedelta(seconds=5),
        )
    store.release(lease=first, now=NOW + timedelta(seconds=1))
    second = store.acquire(
        owner_id="coordinator-B",
        now=NOW + timedelta(seconds=1),
        ttl=timedelta(seconds=5),
    )
    assert second.fencing_token > first.fencing_token


def test_expired_lease_can_be_reclaimed_with_new_fencing_token(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    first = store.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    second = store.acquire(
        owner_id="new",
        now=NOW + timedelta(seconds=2),
        ttl=timedelta(seconds=5),
    )
    assert second.fencing_token == first.fencing_token + 1


def test_ledger_rejects_stale_fencing_token_atomically(tmp_path):
    database = tmp_path / "shared.db"
    lease_store = SQLiteExecutionLease(database)
    ledger = SQLitePaperLedger(database)
    old = lease_store.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    new = lease_store.acquire(
        owner_id="new", now=NOW + timedelta(seconds=2), ttl=timedelta(seconds=5)
    )
    fill = PaperFill(
        proposal_id="stale-fence",
        proposal_hash="hash",
        instrument="NIFTY-FUT",
        side="BUY",
        lots=1,
        lot_size=25,
        assumed_price=25000,
        assumed_at=NOW + timedelta(seconds=2),
    )
    with pytest.raises(ExecutionLeaseDenied, match="stale"):
        ledger.record_fill(
            fill,
            lease_owner_id=old.owner_id,
            fencing_token=old.fencing_token,
            checked_at=NOW + timedelta(seconds=2),
        )
    assert ledger.list_fills() == []
    ledger.record_fill(
        fill,
        lease_owner_id=new.owner_id,
        fencing_token=new.fencing_token,
        checked_at=NOW + timedelta(seconds=2),
    )
    assert len(ledger.list_fills()) == 1


def test_lease_rejects_naive_clock_and_invalid_ttl(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    with pytest.raises(ValueError, match="timezone-aware"):
        store.acquire(
            owner_id="owner",
            now=datetime(2026, 12, 20, 12, 0),
            ttl=timedelta(seconds=1),
        )
    with pytest.raises(ValueError, match="ttl must be positive"):
        store.acquire(owner_id="owner", now=NOW, ttl=timedelta(0))


def test_renew_extends_expiry_without_changing_fencing_token(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    lease = store.acquire(owner_id="worker", now=NOW, ttl=timedelta(seconds=5))
    renewed = store.renew(
        lease=lease,
        now=NOW + timedelta(seconds=2),
        ttl=timedelta(seconds=10),
    )
    assert renewed.fencing_token == lease.fencing_token
    assert renewed.expires_at == NOW + timedelta(seconds=12)
    assert store.current() == renewed


def test_expired_lease_cannot_be_resurrected_by_renewal(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    lease = store.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    with pytest.raises(ExecutionLeaseDenied, match="expired or superseded"):
        store.renew(
            lease=lease,
            now=NOW + timedelta(seconds=1),
            ttl=timedelta(seconds=10),
        )


def test_stale_owner_cannot_release_new_owner_lease(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "shared.db")
    old = store.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    new = store.acquire(owner_id="new", now=NOW + timedelta(seconds=2), ttl=timedelta(seconds=5))
    store.release(lease=old, now=NOW + timedelta(seconds=2))
    assert store.current() == new


def _try_acquire_from_process(database_path, owner_id, output):
    store = SQLiteExecutionLease(database_path)
    try:
        lease = store.acquire(
            owner_id=owner_id,
            now=NOW,
            ttl=timedelta(seconds=30),
        )
        output.put(("acquired", owner_id, lease.fencing_token))
    except ExecutionLeaseDenied:
        output.put(("denied", owner_id, None))


def test_two_processes_cannot_acquire_same_live_lease(tmp_path):
    import multiprocessing

    database = str(tmp_path / "process-race.db")
    # Initialize schema before the child processes contend.
    SQLiteExecutionLease(database)
    context = multiprocessing.get_context("spawn")
    output = context.Queue()
    processes = [
        context.Process(
            target=_try_acquire_from_process,
            args=(database, f"worker-{index}", output),
        )
        for index in range(2)
    ]
    for process in processes:
        process.start()
    results = [output.get(timeout=10) for _ in processes]
    for process in processes:
        process.join(timeout=10)
        assert process.exitcode == 0
    assert sorted(item[0] for item in results) == ["acquired", "denied"]


def test_ledger_insert_failure_rolls_back_without_consuming_proposal(tmp_path):
    database = tmp_path / "failure-injection.db"
    lease_store = SQLiteExecutionLease(database)
    ledger = SQLitePaperLedger(database)
    lease = lease_store.acquire(owner_id="worker", now=NOW, ttl=timedelta(seconds=30))
    fill = PaperFill(
        proposal_id="rollback-check",
        proposal_hash="hash",
        instrument="NIFTY-FUT",
        side="BUY",
        lots=1,
        lot_size=25,
        assumed_price=25000,
        assumed_at=NOW,
    )
    with ledger._connect() as db:
        db.execute(
            """CREATE TRIGGER reject_paper_fill BEFORE INSERT ON paper_fills
            BEGIN SELECT RAISE(ABORT, 'injected write failure'); END"""
        )
    with pytest.raises(PaperExecutionError, match="ledger integrity failure"):
        ledger.record_fill(
            fill,
            lease_owner_id=lease.owner_id,
            fencing_token=lease.fencing_token,
            checked_at=NOW,
        )
    assert ledger.list_fills() == []
    with ledger._connect() as db:
        db.execute("DROP TRIGGER reject_paper_fill")
    ledger.record_fill(
        fill,
        lease_owner_id=lease.owner_id,
        fencing_token=lease.fencing_token,
        checked_at=NOW,
    )
    assert len(ledger.list_fills()) == 1


def test_restart_observes_live_owner_and_allows_takeover_after_expiry(tmp_path):
    database = tmp_path / "restart-recovery.db"
    original = SQLiteExecutionLease(database)
    first = original.acquire(
        owner_id="process-before-restart",
        now=NOW,
        ttl=timedelta(seconds=3),
    )
    restarted = SQLiteExecutionLease(database)
    assert restarted.current() == first
    with pytest.raises(ExecutionLeaseDenied, match="another coordinator"):
        restarted.acquire(
            owner_id="process-after-restart",
            now=NOW + timedelta(seconds=2),
            ttl=timedelta(seconds=5),
        )
    recovered = restarted.acquire(
        owner_id="process-after-restart",
        now=NOW + timedelta(seconds=3),
        ttl=timedelta(seconds=5),
    )
    assert recovered.fencing_token > first.fencing_token


def test_ledger_kill_switch_blocks_fill_after_switch_is_tripped(tmp_path):
    database = tmp_path / "kill-switch-fence.db"
    lease = SQLiteExecutionLease(database).acquire(
        owner_id="paper-worker",
        now=NOW,
        ttl=timedelta(seconds=30),
    )
    ledger = SQLitePaperLedger(database)
    ledger.trip_kill_switch()
    fill = PaperFill(
        proposal_id="blocked-after-kill",
        proposal_hash="hash",
        instrument="NIFTY-FUT",
        side="BUY",
        lots=1,
        lot_size=25,
        assumed_price=25000,
        assumed_at=NOW,
    )
    with pytest.raises(PaperExecutionError, match="kill switch is tripped"):
        ledger.record_fill(
            fill,
            lease_owner_id=lease.owner_id,
            fencing_token=lease.fencing_token,
            checked_at=NOW,
        )
    assert ledger.list_fills() == []


def test_same_owner_cannot_reacquire_live_lease_and_invalidate_holder(tmp_path):
    store_a = SQLiteExecutionLease(tmp_path / "same-owner.db")
    store_b = SQLiteExecutionLease(tmp_path / "same-owner.db")
    lease = store_a.acquire(
        owner_id="shared-coordinator-id",
        now=NOW,
        ttl=timedelta(seconds=10),
    )
    with pytest.raises(ExecutionLeaseDenied, match="another coordinator"):
        store_b.acquire(
            owner_id="shared-coordinator-id",
            now=NOW + timedelta(seconds=1),
            ttl=timedelta(seconds=10),
        )
    assert store_a.current() == lease


def test_release_after_expiry_does_not_clear_reclaimed_lease(tmp_path):
    store = SQLiteExecutionLease(tmp_path / "expired-release.db")
    old = store.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    current = store.acquire(
        owner_id="new",
        now=NOW + timedelta(seconds=2),
        ttl=timedelta(seconds=10),
    )
    store.release(lease=old, now=NOW + timedelta(seconds=2))
    assert store.current() == current


def test_renewal_cannot_extend_another_owners_lease(tmp_path):
    store_a = SQLiteExecutionLease(tmp_path / "renew-fence.db")
    store_b = SQLiteExecutionLease(tmp_path / "renew-fence.db")
    old = store_a.acquire(owner_id="old", now=NOW, ttl=timedelta(seconds=1))
    current = store_b.acquire(
        owner_id="new", now=NOW + timedelta(seconds=2), ttl=timedelta(seconds=10)
    )
    with pytest.raises(ExecutionLeaseDenied, match="expired or superseded"):
        store_a.renew(
            lease=old,
            now=NOW + timedelta(seconds=2),
            ttl=timedelta(seconds=30),
        )
    assert store_b.current() == current


def test_kill_switch_trip_survives_ledger_restart(tmp_path):
    database = tmp_path / "kill-switch-restart.db"
    first_process = SQLitePaperLedger(database)
    first_process.trip_kill_switch()
    restarted_process = SQLitePaperLedger(database)
    assert restarted_process.kill_switch.value == "tripped"


def test_kill_switch_reset_requires_explicit_confirmation_and_persists(tmp_path):
    database = tmp_path / "kill-switch-reset.db"
    ledger = SQLitePaperLedger(database)
    ledger.trip_kill_switch()
    with pytest.raises(PaperExecutionError, match="explicit operator confirmation"):
        ledger.reset_kill_switch(operator_confirmed=False)
    assert ledger.kill_switch.value == "tripped"
    ledger.reset_kill_switch(operator_confirmed=True)
    assert SQLitePaperLedger(database).kill_switch.value == "armed"


def test_fill_is_rejected_when_fencing_details_are_partial(tmp_path):
    database = tmp_path / "partial-fence.db"
    ledger = SQLitePaperLedger(database)
    fill = PaperFill(
        proposal_id="partial-fence",
        proposal_hash="hash",
        instrument="NIFTY-FUT",
        side="BUY",
        lots=1,
        lot_size=25,
        assumed_price=25000,
        assumed_at=NOW,
    )
    with pytest.raises(PaperExecutionError, match="complete execution fencing"):
        ledger.record_fill(
            fill,
            lease_owner_id="worker",
            checked_at=NOW,
        )
    assert ledger.list_fills() == []
