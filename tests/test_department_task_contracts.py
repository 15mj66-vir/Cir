from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.contracts import (
    DepartmentTaskEnvelope,
    DepartmentTaskStatus,
)


def valid_envelope(**overrides):
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    values = {
        "task_id": "task-001",
        "department_id": "market-intelligence",
        "correlation_id": "corr-001",
        "schema_version": 1,
        "source_refs": ["feed:nse:sequence:100"],
        "created_at": now,
        "expires_at": now + timedelta(minutes=5),
        "status": DepartmentTaskStatus.QUEUED,
        "payload": {"instrument": "NIFTY", "timeframe": "5m"},
    }
    values.update(overrides)
    return DepartmentTaskEnvelope(**values)


def test_department_task_envelope_accepts_valid_versioned_handoff():
    task = valid_envelope()
    assert task.schema_version == 1
    assert task.department_id == "market-intelligence"
    assert task.status is DepartmentTaskStatus.QUEUED
    assert task.payload["instrument"] == "NIFTY"


def test_department_task_envelope_rejects_unknown_schema_version():
    with pytest.raises(ValidationError):
        valid_envelope(schema_version=2)


def test_department_task_envelope_rejects_expiry_before_or_at_creation():
    now = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
    with pytest.raises(ValidationError, match="later than creation"):
        valid_envelope(expires_at=now)


def test_department_task_envelope_requires_timezone_aware_timestamps():
    with pytest.raises(ValidationError):
        valid_envelope(created_at=datetime(2026, 12, 20, 12, 0))


def test_department_task_envelope_rejects_non_json_and_non_finite_payloads():
    with pytest.raises(ValidationError, match="finite JSON-compatible"):
        valid_envelope(payload={"value": float("nan")})
    with pytest.raises(ValidationError, match="finite JSON-compatible"):
        valid_envelope(payload={"value": object()})


def test_department_task_envelope_rejects_empty_or_oversized_source_refs():
    with pytest.raises(ValidationError, match="source references"):
        valid_envelope(source_refs=[""])
    with pytest.raises(ValidationError, match="source references"):
        valid_envelope(source_refs=["x" * 513])


def test_department_task_envelope_rejects_unknown_fields():
    with pytest.raises(ValidationError):
        valid_envelope(unreviewed_permission="live_execution")
