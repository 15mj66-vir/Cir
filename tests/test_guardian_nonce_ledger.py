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

def test_existing_ledger_with_wrong_primary_key_fails_closed(tmp_path):
    import sqlite3

    path = tmp_path / "malformed-guardian.db"
    with sqlite3.connect(path) as db:
        db.execute(
            """
            CREATE TABLE guardian_nonce (
                guardian_id TEXT NOT NULL,
                nonce TEXT NOT NULL PRIMARY KEY,
                proposal_hash TEXT NOT NULL,
                consumed_at TEXT NOT NULL
            )
            """
        )
        db.execute("PRAGMA user_version=1")

    with pytest.raises(GuardianNonceLedgerError, match="schema is corrupt"):
        GuardianNonceLedger(path)

def test_existing_ledger_with_missing_declared_type_fails_closed(tmp_path):
    import sqlite3

    path = tmp_path / "missing-type-guardian.db"
    with sqlite3.connect(path) as db:
        db.execute(
            """
            CREATE TABLE guardian_nonce (
                guardian_id NOT NULL,
                nonce TEXT NOT NULL,
                proposal_hash TEXT NOT NULL,
                consumed_at TEXT NOT NULL,
                PRIMARY KEY (guardian_id, nonce)
            )
            """
        )
        db.execute("PRAGMA user_version=1")

    with pytest.raises(GuardianNonceLedgerError, match="schema is corrupt"):
        GuardianNonceLedger(path)



@pytest.mark.parametrize(
    ("guardian_id", "nonce", "consumed_at"),
    [
        (None, NONCE, NOW),
        (GUARDIAN, None, NOW),
        (GUARDIAN, NONCE, "2026-12-25T10:00:00+00:00"),
    ],
)
def test_shared_transaction_rejects_wrong_runtime_types(
    tmp_path, guardian_id, nonce, consumed_at
):
    import sqlite3

    db = sqlite3.connect(tmp_path / "typed-input.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("BEGIN IMMEDIATE")
    with pytest.raises(GuardianNonceLedgerError):
        ledger.consume_in_transaction(
            guardian_id, nonce, HASH, consumed_at=consumed_at
        )
    assert db.in_transaction
    db.execute("ROLLBACK")
    assert db.execute("SELECT COUNT(*) FROM guardian_nonce").fetchone()[0] == 0
    ledger.close()
    db.close()


@pytest.mark.parametrize(
    "column_definition",
    [
        "proposal_hash TEXT",
        "consumed_at TEXT",
    ],
)
def test_existing_ledger_with_nullable_required_column_fails_closed(
    tmp_path, column_definition
):
    import sqlite3

    path = tmp_path / "nullable-guardian.db"
    with sqlite3.connect(path) as db:
        db.execute(
            f"""
            CREATE TABLE guardian_nonce (
                guardian_id TEXT NOT NULL,
                nonce TEXT NOT NULL,
                proposal_hash {column_definition},
                consumed_at TEXT NOT NULL,
                PRIMARY KEY (guardian_id, nonce)
            )
            """
        )
        db.execute("PRAGMA user_version=1")

    with pytest.raises(GuardianNonceLedgerError, match="schema is corrupt"):
        GuardianNonceLedger(path)


def test_existing_ledger_with_reversed_composite_primary_key_fails_closed(tmp_path):
    import sqlite3

    path = tmp_path / "reversed-primary-key-guardian.db"
    with sqlite3.connect(path) as db:
        db.execute(
            """
            CREATE TABLE guardian_nonce (
                guardian_id TEXT NOT NULL,
                nonce TEXT NOT NULL,
                proposal_hash TEXT NOT NULL,
                consumed_at TEXT NOT NULL,
                PRIMARY KEY (nonce, guardian_id)
            )
            """
        )
        db.execute("PRAGMA user_version=1")

    with pytest.raises(GuardianNonceLedgerError, match="schema is corrupt"):
        GuardianNonceLedger(path)

def test_shared_transaction_duplicate_replay_does_not_rollback_callers_work(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "caller-owned-replay.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("BEGIN IMMEDIATE")
    ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    with pytest.raises(GuardianNonceReplayError):
        ledger.consume_in_transaction(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    # The ledger rejects replay but must not commit or roll back a transaction
    # whose ownership belongs to PaperBroker/the caller.
    assert db.in_transaction
    assert ledger.contains(GUARDIAN, NONCE, HASH)
    db.execute("ROLLBACK")
    assert not ledger.contains(GUARDIAN, NONCE, HASH)
    ledger.close()
    db.close()


def test_standalone_consume_does_not_rollback_caller_transaction(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "caller-owned-consume.db", isolation_level=None)
    ledger = GuardianNonceLedger(connection=db)
    db.execute("CREATE TABLE caller_work (value TEXT NOT NULL)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_work VALUES ('preserve-me')")

    with pytest.raises(GuardianNonceLedgerError, match="use consume_in_transaction"):
        ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    assert db.in_transaction
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.execute("COMMIT")
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    ledger.close()
    db.close()


def test_ledger_initialization_does_not_rollback_existing_caller_transaction(tmp_path):
    import sqlite3

    db = sqlite3.connect(tmp_path / "caller-owned-initialize.db", isolation_level=None)
    db.execute("CREATE TABLE caller_work (value TEXT NOT NULL)")
    db.execute("BEGIN IMMEDIATE")
    db.execute("INSERT INTO caller_work VALUES ('preserve-me')")

    with pytest.raises(GuardianNonceLedgerError, match="idle SQLite connection"):
        GuardianNonceLedger(connection=db)

    assert db.in_transaction
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.execute("COMMIT")
    assert db.execute("SELECT value FROM caller_work").fetchone()[0] == "preserve-me"
    db.close()


def test_standalone_consume_rolls_back_after_base_exception(tmp_path, monkeypatch):
    ledger = GuardianNonceLedger(tmp_path / "interrupted-consume.db")
    original = ledger.consume_in_transaction

    class SimulatedNonceInterruption(BaseException):
        pass

    def insert_then_interrupt(*args, **kwargs):
        original(*args, **kwargs)
        raise SimulatedNonceInterruption("interrupted after nonce insert")

    monkeypatch.setattr(ledger, "consume_in_transaction", insert_then_interrupt)
    with pytest.raises(SimulatedNonceInterruption):
        ledger.consume(GUARDIAN, NONCE, HASH, consumed_at=NOW)

    assert not ledger._db.in_transaction
    assert not ledger.contains(GUARDIAN, NONCE, HASH)
    ledger.close()
