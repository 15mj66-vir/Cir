from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from akhand_arth.guardian_nonce_ledger import (
    GuardianNonceLedger,
    GuardianNonceLedgerError,
    GuardianNonceReplayError,
)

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
