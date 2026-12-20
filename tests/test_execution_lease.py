from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.execution_lease import (
    ExecutionLeaseDenied,
    SQLiteExecutionLease,
)
from akhand_arth.paper_execution import (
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
        proposal_id="stale-fence", proposal_hash="hash", instrument="NIFTY-FUT",
        side="BUY", lots=1, lot_size=25, assumed_price=25000,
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
            owner_id="owner", now=datetime(2026, 12, 20, 12, 0),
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
    new = store.acquire(
        owner_id="new", now=NOW + timedelta(seconds=2), ttl=timedelta(seconds=5)
    )
    store.release(lease=old, now=NOW + timedelta(seconds=2))
    assert store.current() == new
