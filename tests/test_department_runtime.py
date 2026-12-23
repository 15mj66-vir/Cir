from datetime import UTC, datetime

import pytest

from akhand_arth.department_credentials import WorkloadCredentialManager
from akhand_arth.department_runtime import load_department_output_runtime


def set_runtime_env(monkeypatch, token, *, key_hex=None, principal=None):
    secret = b"r" * 32
    issuer = WorkloadCredentialManager({"runtime-v1": secret}, "runtime-v1")
    credential = issuer.issue(principal or "department-data-core-research")
    monkeypatch.setenv("AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID", "runtime-v1")
    monkeypatch.setenv(
        "AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX",
        key_hex if key_hex is not None else secret.hex(),
    )
    monkeypatch.setenv(
        "AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL",
        token if token is not None else credential,
    )
    return credential


def test_runtime_bootstrap_requires_all_security_environment(monkeypatch, tmp_path):
    for name in (
        "AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID",
        "AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX",
        "AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL",
    ):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(RuntimeError, match="not configured"):
        load_department_output_runtime(tmp_path)


@pytest.mark.parametrize("key_hex", ["not-hex", "aa"])
def test_runtime_bootstrap_rejects_invalid_or_short_verifier_key(
    monkeypatch, tmp_path, key_hex
):
    set_runtime_env(monkeypatch, token=None, key_hex=key_hex)
    with pytest.raises(RuntimeError, match="hexadecimal|at least 32 bytes"):
        load_department_output_runtime(tmp_path)


def test_runtime_bootstrap_accepts_only_externally_signed_core_principal(
    monkeypatch, tmp_path
):
    token = set_runtime_env(monkeypatch, token=None)
    adapter, configured = load_department_output_runtime(tmp_path)

    assert configured == token
    prepared = adapter.prepare(
        workload_credential=configured,
        principal_id="department-data-core-research",
        department_id="core-research",
        output_scope="cross-review.advisory",
        record_id="runtime-test-task",
        payload={"advisory_only": True},
        now=datetime.now(UTC),
    )
    assert prepared.principal_id == "department-data-core-research"


def test_runtime_bootstrap_rejects_credential_for_another_department(
    monkeypatch, tmp_path
):
    set_runtime_env(
        monkeypatch,
        token=None,
        principal="department-data-market-intelligence",
    )
    with pytest.raises(RuntimeError, match="not assigned to core-research"):
        load_department_output_runtime(tmp_path)
