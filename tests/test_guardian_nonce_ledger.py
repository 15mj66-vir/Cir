from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from akhand_arth.guardian_nonce_ledger import (
    GuardianNonceLedger,
    GuardianNonceLedgerError,
    GuardianNonceReplayError,
)
from akhand_arth.store import SqliteStore

GUARDIAN = "independent-risk-guardian"
NONCE = "nonce-1234567890123456"
HASH = "a" * 64
NOW = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)


def test_nonce_is_consumed_once_and_survives_restart(tmp_path):
    path = tmp_path / "guardian.db"
    ledger = GuardianNonceLedger(path)
    ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    assert ledger.contains(GUARDIAN, NONCE, HASH)
    ledger.close()

    reopened = GuardianNonceLedger(path)
    with pytest.raises(GuardianNonceReplayError):
        reopened.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    reopened.close()


def test_nonce_cannot_be_rebound_to_another_proposal(tmp_path):
    ledger = GuardianNonceLedger(tmp_path / "guardian.db")
    ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    with pytest.raises(GuardianNonceReplayError):
        ledger.consume(GUARDIAN, NONCE, "b" * 64, consumed_at=NOW)
    ledger.close()


def test_same_nonce_for_different_guardian_is_separate_scope(tmp_path):
    ledger = GuardianNonceLedger(tmp_path / "guardian.db")
    ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    ledger.consume("guardian-secondary", NONCE, HASH, consumed_at=NOW)
    ledger.close()


def test_concurrent_duplicate_consumption_has_one_winner(tmp_path):
    path = tmp_path / "guardian.db"

    def attempt(_):
        ledger = GuardianNonceLedger(path)
        try:
            ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
            return "accepted"
        except GuardianNonceReplayError:
            return "rejected"
        finally:
            ledger.close()

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, range(8)))
    assert results.count("accepted") == 1
    assert results.count("rejected") == 7


@pytest.mark.parametrize(
    ("guardian_id", "nonce", "proposal_hash"),
    [
        ("", NONCE, HASH),
        (GUARDIAN, "short", HASH),
        (GUARDIAN, NONCE, "not-a-hash"),
    ],
)
def test_invalid_nonce_binding_fails_closed(tmp_path, guardian_id, nonce, proposal_hash):
    ledger = GuardianNonceLedger(tmp_path / "guardian.db")
    with pytest.raises(GuardianNonceLedgerError):
        ledger.consume(guardian_id, nonce, proposal_hash, consumed_at=NOW)
    ledger.close()


def test_naive_timestamp_is_rejected(tmp_path):
    ledger = GuardianNonceLedger(tmp_path / "guardian.db")
    with pytest.raises(GuardianNonceLedgerError, match="timezone-aware"):
        ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=datetime(2026, 12, 25))
    ledger.close()



def test_shared_connection_nonce_rolls_back_with_paper_state(tmp_path):
    import sqlite3

    path = tmp_path / "shared.db"
    db = sqlite3.connect(path, isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("CREATE TABLE paper_state (proposal_id TEXT PRIMARY KEY)")
    db.execute("BEGIN IMMEDIATE")
    ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    db.execute("INSERT INTO paper_state VALUES (?)", ("proposal-1",))
    db.execute("ROLLBACK")

    assert not ledger.contains(GUARDIAN, NONCE, HASH)
    assert db.execute("SELECT COUNT(*) FROM paper_state").fetchone()[0] == 0
    ledger.close()  # A shared connection remains owned by the caller.
    db.close()


def test_shared_connection_commits_nonce_and_paper_state_together(tmp_path):
    import sqlite3

    path = tmp_path / "shared.db"
    db = sqlite3.connect(path, isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("CREATE TABLE paper_state (proposal_id TEXT PRIMARY KEY)")
    db.execute("BEGIN IMMEDIATE")
    ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    db.execute("INSERT INTO paper_state VALUES (?)", ("proposal-1",))
    db.execute("COMMIT")

    assert ledger.contains(GUARDIAN, NONCE, HASH)
    assert db.execute("SELECT proposal_id FROM paper_state").fetchone()[0] == "proposal-1"
    ledger.close()
    db.close()


def test_shared_connection_requires_caller_transaction(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "shared.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    with pytest.raises(GuardianNonceLedgerError, match="caller-owned"):
        ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    ledger.close()
    db.close()



def test_paper_store_and_guardian_nonce_share_atomic_transaction(tmp_path):
    store = SqliteStore(tmp_path / "paper.db")
    ledger = GuardianNonceLedger(connection=store.connection)
    paper_state = {
        "orders": {},
        "positions": {},
        "killed": False,
        "day": "2026-12-25",
        "realised_today": 0.0,
    }

    with pytest.raises(RuntimeError, match="simulated persistence failure"):
        with store.transaction():
            ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)
            store.save_in_transaction(paper_state)
            raise RuntimeError("simulated persistence failure")

    assert not ledger.contains(GUARDIAN, NONCE, HASH)
    assert store.load() is None

    with store.transaction():
        ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)
        store.save_in_transaction(paper_state)

    assert ledger.contains(GUARDIAN, NONCE, HASH)
    assert store.load() == paper_state
    ledger.close()  # Shared connection remains owned by SqliteStore.
    store.close()


def test_store_save_in_transaction_requires_active_transaction(tmp_path):
    store = SqliteStore(tmp_path / "paper.db")
    paper_state = {
        "orders": {},
        "positions": {},
        "killed": False,
        "day": "2026-12-25",
        "realised_today": 0.0,
    }
    with pytest.raises(RuntimeError, match="active store transaction"):
        store.save_in_transaction(paper_state)
    store.close()

class SimulatedNonceInterruption(BaseException):
    """Model a cancellation/interruption after the nonce INSERT."""


def test_owned_nonce_transaction_rolls_back_on_base_exception(tmp_path, monkeypatch):
    ledger = GuardianNonceLedger(tmp_path / "interrupted-nonce.db")
    original_consume = ledger.consume_in_transaction

    def interrupt_after_insert(guardian_id, nonce, proposal_hash, *, consumed_at=None):
        original_consume(
            guardian_id, nonce, proposal_hash, consumed_at=consumed_at
        )
        raise SimulatedNonceInterruption("interrupted before nonce COMMIT")

    monkeypatch.setattr(ledger, "consume_in_transaction", interrupt_after_insert)
    with pytest.raises(SimulatedNonceInterruption):
        ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    assert not ledger.contains(GUARDIAN, NONCE, HASH)
    assert not ledger._db.in_transaction
    ledger.close()


def test_standalone_consume_rejects_active_caller_transaction_without_rollback(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "caller-transaction.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("CREATE TABLE caller_work (value TEXT)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_work VALUES ('preserve-me')")

    with pytest.raises(GuardianNonceLedgerError, match="idle SQLite connection"):
        ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    assert db.in_transaction
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.execute("COMMIT")
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    ledger.close()
    db.close()


def test_shared_ledger_initialization_rejects_active_transaction_without_rollback(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "caller-initialization.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("CREATE TABLE caller_work (value TEXT)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_work VALUES ('preserve-me')")

    with pytest.raises(GuardianNonceLedgerError, match="initialization requires an idle"):
        GuardianNonceLedger(connection=db)

    assert db.in_transaction
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.execute("COMMIT")
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    ledger.close()
    db.close()


def test_duplicate_in_transaction_preserves_callers_transaction(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "duplicate-caller-transaction.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)
    db.execute("CREATE TABLE caller_work (value TEXT)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_work VALUES ('preserve-me')")

    with pytest.raises(GuardianNonceReplayError):
        ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    assert db.in_transaction
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.execute("COMMIT")
    assert ledger.contains(GUARDIAN, NONCE, HASH)
    ledger.close()
    db.close()
