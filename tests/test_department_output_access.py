from datetime import UTC, datetime

import pytest

from akhand_arth.department_credentials import WorkloadCredentialManager
from akhand_arth.department_identity import default_department_access_controller
from akhand_arth.department_output_access import (
    ScopedDepartmentOutputAdapter,
    SqliteDepartmentOutputStore,
)
from akhand_arth.department_registry import DEFAULT_DEPARTMENT_REGISTRY

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
DEPARTMENT = "order-flow-microstructure"
PRINCIPAL = f"department-data-{DEPARTMENT}"
CREDENTIALS = WorkloadCredentialManager(
    {"test-key": b"o" * 32}, "test-key", clock=lambda: NOW
)


def adapter(sink, *, max_payload_bytes=262_144):
    return ScopedDepartmentOutputAdapter(
        default_department_access_controller(DEFAULT_DEPARTMENT_REGISTRY),
        CREDENTIALS,
        sink,
        max_payload_bytes=max_payload_bytes,
    )


def publish(target, **overrides):
    values = {
        "workload_credential": CREDENTIALS.issue(PRINCIPAL),
        "principal_id": PRINCIPAL,
        "department_id": DEPARTMENT,
        "output_scope": "microstructure.feature",
        "record_id": "feature-0001",
        "payload": {"imbalance": 0.42, "source_count": 3},
        "now": NOW,
    }
    values.update(overrides)
    return target.publish(**values)


def test_authorized_output_is_persisted_with_identity_audit(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    assert publish(adapter(store)) is True
    saved = store.get(DEPARTMENT, "microstructure.feature", "feature-0001")
    assert saved is not None
    assert saved["principal_id"] == PRINCIPAL
    assert saved["credential_id"]
    assert saved["payload"] == {"imbalance": 0.42, "source_count": 3}
    store.close()


def test_output_write_is_idempotent_but_rejects_conflicting_replay(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    target = adapter(store)
    assert publish(target) is True
    assert publish(target) is False
    with pytest.raises(ValueError, match="different content"):
        publish(target, payload={"imbalance": 0.99})
    store.close()


def test_wrong_department_principal_and_undeclared_scope_are_denied(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    target = adapter(store)
    with pytest.raises(PermissionError, match="not assigned"):
        publish(
            target,
            workload_credential=CREDENTIALS.issue("department-data-market-intelligence"),
            principal_id="department-data-market-intelligence",
        )
    with pytest.raises(PermissionError, match="not declared"):
        publish(target, output_scope="risk.decision")
    assert store.get(DEPARTMENT, "microstructure.feature", "feature-0001") is None
    store.close()


def test_missing_wrong_or_revoked_credentials_are_denied(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    target = adapter(store)
    with pytest.raises(PermissionError, match="invalid workload credential"):
        publish(target, workload_credential="")
    with pytest.raises(PermissionError, match="does not identify"):
        publish(
            target,
            workload_credential=CREDENTIALS.issue("department-data-market-intelligence"),
        )
    revoked = CREDENTIALS.issue(PRINCIPAL)
    CREDENTIALS.revoke(revoked)
    with pytest.raises(PermissionError, match="invalid workload credential"):
        publish(target, workload_credential=revoked)
    assert store.get(DEPARTMENT, "microstructure.feature", "feature-0001") is None
    store.close()


def test_non_json_and_oversized_payloads_are_rejected_before_storage(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    target = adapter(store, max_payload_bytes=32)
    with pytest.raises(ValueError, match="finite JSON"):
        publish(target, payload={"bad": float("nan")})
    with pytest.raises(ValueError, match="size limit"):
        publish(target, payload={"text": "x" * 100})
    assert store.get(DEPARTMENT, "microstructure.feature", "feature-0001") is None
    store.close()


def test_empty_payload_and_naive_timestamp_are_rejected(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    target = adapter(store)
    with pytest.raises(ValueError, match="non-empty"):
        publish(target, payload={})
    with pytest.raises(ValueError, match="timezone-aware"):
        publish(target, now=datetime(2026, 12, 20, 10, 0))
    store.close()


def test_store_rejects_conflicting_output_identity(tmp_path):
    store = SqliteDepartmentOutputStore(tmp_path / "outputs.db")
    assert publish(adapter(store)) is True
    with pytest.raises(ValueError, match="different content"):
        store.write(
            department_id=DEPARTMENT,
            output_scope="microstructure.feature",
            record_id="feature-0001",
            principal_id=PRINCIPAL,
            credential_id="different-credential",
            payload_json='{"different":true}',
            created_at=NOW,
        )
    store.close()
