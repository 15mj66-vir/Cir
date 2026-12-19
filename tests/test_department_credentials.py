from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.department_credentials import (
    SqliteCredentialRevocationStore,
    WorkloadCredentialManager,
)

NOW = datetime(2026, 12, 20, 9, 30, tzinfo=UTC)
KEY_A = b"a" * 32
KEY_B = b"b" * 32


def manager(**kwargs):
    return WorkloadCredentialManager(
        {"key-1": KEY_A},
        "key-1",
        clock=lambda: NOW,
        **kwargs,
    )


def test_issue_and_authenticate_returns_only_signed_principal_identity():
    auth = manager()
    token = auth.issue("department-data-technical-analysis")
    identity = auth.authenticate(token)

    assert identity.principal_id == "department-data-technical-analysis"
    assert identity.key_id == "key-1"
    assert identity.expires_at > NOW


def test_token_tampering_and_wrong_audience_are_rejected():
    auth = manager()
    token = auth.issue("department-worker")
    parts = token.split(".")
    parts[1] = ("A" if parts[1][0] != "A" else "B") + parts[1][1:]
    with pytest.raises(PermissionError, match="invalid"):
        auth.authenticate(".".join(parts))

    with pytest.raises(PermissionError):
        manager(audience="different-service").authenticate(token)


def test_expired_and_future_credentials_are_rejected():
    clock = [NOW]
    auth = WorkloadCredentialManager(
        {"key-1": KEY_A}, "key-1", clock=lambda: clock[0]
    )
    token = auth.issue("department-worker", lifetime=timedelta(seconds=2))
    clock[0] += timedelta(seconds=2)
    with pytest.raises(PermissionError, match="invalid"):
        auth.authenticate(token)

    clock[0] = NOW + timedelta(seconds=10)
    future_auth = WorkloadCredentialManager(
        {"key-1": KEY_A}, "key-1", clock=lambda: clock[0]
    )
    future_token = future_auth.issue("department-worker")
    clock[0] = NOW
    with pytest.raises(PermissionError, match="invalid"):
        future_auth.authenticate(future_token)


def test_revocation_is_immediate_and_token_specific():
    auth = manager()
    token = auth.issue("department-worker")
    credential_id = auth.revoke(token)
    assert credential_id
    with pytest.raises(PermissionError, match="invalid"):
        auth.authenticate(token)


def test_key_rotation_accepts_old_key_until_retirement():
    auth = manager()
    old_token = auth.issue("department-worker")
    auth.rotate("key-2", KEY_B)
    new_token = auth.issue("department-auditor")

    assert auth.authenticate(old_token).key_id == "key-1"
    assert auth.authenticate(new_token).key_id == "key-2"
    auth.retire_key("key-1")
    with pytest.raises(PermissionError, match="invalid"):
        auth.authenticate(old_token)
    assert auth.authenticate(new_token).principal_id == "department-auditor"


@pytest.mark.parametrize(
    "keys,active",
    [
        ({"key-1": b"short"}, "key-1"),
        ({"key-1": KEY_A}, "missing"),
    ],
)
def test_keyring_rejects_short_secrets_or_missing_active_key(keys, active):
    with pytest.raises(ValueError):
        WorkloadCredentialManager(keys, active, clock=lambda: NOW)


def test_rotation_rejects_key_reuse_and_retiring_active_key():
    auth = manager()
    with pytest.raises(ValueError, match="already exists"):
        auth.rotate("key-1", KEY_B)
    with pytest.raises(ValueError, match="active"):
        auth.retire_key("key-1")
    auth.rotate("key-2", KEY_B)
    with pytest.raises(ValueError, match="unknown"):
        auth.retire_key("unknown")


def test_credential_lifetime_is_bounded():
    auth = manager()
    with pytest.raises(ValueError, match="allowed window"):
        auth.issue("department-worker", lifetime=timedelta(hours=2))
    with pytest.raises(ValueError, match="at most one hour"):
        WorkloadCredentialManager(
            {"key-1": KEY_A},
            "key-1",
            clock=lambda: NOW,
            max_lifetime=timedelta(hours=2),
        )


def test_naive_clock_is_rejected():
    auth = WorkloadCredentialManager(
        {"key-1": KEY_A},
        "key-1",
        clock=lambda: datetime(2026, 12, 20, 9, 30),
    )
    with pytest.raises(ValueError, match="timezone-aware"):
        auth.issue("department-worker")


def test_revocation_ledger_can_be_shared_across_manager_restarts():
    revoked = set()
    first = manager(revoked_ids=revoked)
    token = first.issue("department-worker")
    first.revoke(token)

    restarted = WorkloadCredentialManager(
        {"key-1": KEY_A},
        "key-1",
        clock=lambda: NOW,
        revoked_ids=revoked,
    )
    with pytest.raises(PermissionError, match="invalid"):
        restarted.authenticate(token)



def test_sqlite_revocation_store_survives_manager_restart(tmp_path):
    path = tmp_path / "revocations.db"
    store = SqliteCredentialRevocationStore(path)
    first = WorkloadCredentialManager(
        {"key-1": KEY_A},
        "key-1",
        clock=lambda: NOW,
        revoked_ids=store,
    )
    token = first.issue("department-worker")
    first.revoke(token)
    store.close()

    restarted_store = SqliteCredentialRevocationStore(path)
    restarted = WorkloadCredentialManager(
        {"key-1": KEY_A},
        "key-1",
        clock=lambda: NOW,
        revoked_ids=restarted_store,
    )
    with pytest.raises(PermissionError, match="invalid"):
        restarted.authenticate(token)
    restarted_store.close()


def test_sqlite_revocation_store_rejects_naive_revocation_time(tmp_path):
    store = SqliteCredentialRevocationStore(tmp_path / "revocations.db")
    with pytest.raises(ValueError, match="timezone-aware"):
        store.revoke("credential-1", now=datetime(2026, 12, 20, 9, 30))
    store.close()



def test_sqlite_revocation_store_rejects_empty_credential_id(tmp_path):
    store = SqliteCredentialRevocationStore(tmp_path / "revocations.db")
    with pytest.raises(ValueError, match="credential ID"):
        store.revoke("")
    store.close()
