from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.contracts import DepartmentTaskEnvelope, TaskStatus


def valid_envelope(**changes):
    created = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    body = {
        "department_id": "market-intelligence",
        "task_id": "task-001",
        "correlation_id": "corr-001",
        "schema_version": "1.0",
        "source_refs": ["market-event:evt-001"],
        "created_at": created,
        "expires_at": created + timedelta(minutes=5),
        "status": TaskStatus.QUEUED,
        "payload": {"instrument": "NIFTY"},
    }
    return DepartmentTaskEnvelope(**(body | changes))


def test_department_task_envelope_round_trips_versioned_provenance():
    envelope = valid_envelope()
    assert envelope.department_id == "market-intelligence"
    assert envelope.correlation_id == "corr-001"
    assert envelope.source_refs == ["market-event:evt-001"]
    assert envelope.schema_version == "1.0"
    assert envelope.status is TaskStatus.QUEUED


def test_department_task_envelope_rejects_expiry_not_after_creation():
    created = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)
    with pytest.raises(ValidationError, match="expires_at must be later"):
        valid_envelope(expires_at=created)


def test_department_task_envelope_rejects_unknown_fields():
    with pytest.raises(ValidationError, match="extra_forbidden"):
        valid_envelope(unreviewed_permission="broker_order")


def test_department_task_envelope_is_immutable():
    envelope = valid_envelope()
    with pytest.raises(ValidationError, match="frozen_instance"):
        envelope.status = TaskStatus.RUNNING


def test_department_task_envelope_requires_timezone_aware_timestamps():
    with pytest.raises(ValidationError):
        valid_envelope(created_at=datetime(2026, 12, 20, 10, 0))
