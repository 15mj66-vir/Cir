from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime

import pytest

from akhand_arth.guardian_nonce_store import (
    GuardianNonceError,
    GuardianNonceReplay,
    GuardianNonceStore,
)

GUARDIAN = "independent-risk-guardian"
NONCE = "nonce-0123456789abcdef"
DIGEST = "a" * 64
NOW = datetime(2026, 12, 25, 10, 0, tzinfo=UTC)


def consume(store: GuardianNonceStore, nonce: str = NONCE, digest: str = DIGEST):
    store.consume(
        guardian_id=GUARDIAN,
        nonce=nonce,
        proposal_hash=digest,
        consumed_at=NOW,
    )


def test_nonce_consumption_is_durable_across_store_restart(tmp_path):
    path = tmp_path / "guardian.sqlite"
    first = GuardianNonceStore(path)
    consume(first)
    assert first.contains(guardian_id=GUARDIAN, nonce=NONCE)

    restarted = GuardianNonceStore(path)
    with pytest.raises(GuardianNonceReplay):
        consume(restarted)


def test_duplicate_nonce_is_rejected_even_for_different_proposal(tmp_path):
    store = GuardianNonceStore(tmp_path / "guardian.sqlite")
    consume(store)
    with pytest.raises(GuardianNonceReplay):
        consume(store, digest="b" * 64)


def test_concurrent_consumption_allows_exactly_one_winner(tmp_path):
    path = tmp_path / "guardian.sqlite"
    stores = [GuardianNonceStore(path) for _ in range(8)]

    def attempt(store):
        try:
            consume(store)
            return "accepted"
        except GuardianNonceReplay:
            return "replayed"

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(attempt, stores))

    assert results.count("accepted") == 1
    assert results.count("replayed") == 7


@pytest.mark.parametrize(
    ("guardian_id", "nonce", "digest", "when"),
    [
        ("other-guardian", NONCE, DIGEST, NOW),
        (GUARDIAN, "short", DIGEST, NOW),
        (GUARDIAN, NONCE, "not-a-digest", NOW),
        (GUARDIAN, NONCE, DIGEST, datetime(2026, 12, 25, 10, 0)),
    ],
)
def test_invalid_identity_nonce_digest_or_clock_fails_closed(
    tmp_path, guardian_id, nonce, digest, when
):
    store = GuardianNonceStore(tmp_path / "guardian.sqlite")
    with pytest.raises(GuardianNonceError):
        store.consume(
            guardian_id=guardian_id,
            nonce=nonce,
            proposal_hash=digest,
            consumed_at=when,
        )
    assert not store.contains(guardian_id=GUARDIAN, nonce=NONCE)


def test_corrupt_ledger_schema_fails_closed(tmp_path):
    path = tmp_path / "guardian.sqlite"
    with sqlite3.connect(path) as db:
        db.execute(
            "CREATE TABLE guardian_nonce_meta "
            "(id INTEGER PRIMARY KEY CHECK (id = 1), version INTEGER NOT NULL)"
        )
        db.execute(
            "INSERT INTO guardian_nonce_meta(id, version) VALUES (1, 999)"
        )
    with pytest.raises(GuardianNonceError, match="unsupported"):
        GuardianNonceStore(path)


def test_failed_insert_rolls_back_nonce_consumption(tmp_path):
    path = tmp_path / "guardian.sqlite"
    store = GuardianNonceStore(path)
    with sqlite3.connect(path) as db:
        db.execute("DROP TABLE guardian_nonce_consumptions")
        db.execute(
            "CREATE TABLE guardian_nonce_consumptions "
            "(guardian_id TEXT NOT NULL, nonce TEXT NOT NULL, "
            "proposal_hash TEXT NOT NULL, consumed_at TEXT NOT NULL, "
            "PRIMARY KEY (guardian_id, nonce), "
            "CHECK (length(proposal_hash) = 1))"
        )
    with pytest.raises(sqlite3.IntegrityError):
        consume(store)
    assert not store.contains(guardian_id=GUARDIAN, nonce=NONCE)
