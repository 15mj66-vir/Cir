"""Fail-closed in-process routing for versioned department task envelopes.

This is a bounded adapter, not a durable queue or distributed worker service.
Only explicitly registered department orchestrators can receive tasks.
"""
from __future__ import annotations

from datetime import UTC, datetime

from pydantic import Field

from .contracts import (
    AgentTask,
    Contract,
    DepartmentTaskEnvelope,
    TaskStatus,
)
from .orchestration import AdvisoryOrchestrator, AgentRun


class DepartmentDispatch(Contract):
    department_id: str
    task_id: str
    correlation_id: str
    schema_version: str
    dispatched_at: datetime
    runs: list[AgentRun]


class DepartmentRouter:
    """Route only queued, unexpired v1.0 envelopes to explicitly registered teams."""

    SUPPORTED_SCHEMA = "1.0"

    def __init__(self, departments: dict[str, AdvisoryOrchestrator]) -> None:
        self._departments = dict(departments)
        if not self._departments:
            raise ValueError("at least one department must be registered")
        if any(not key.strip() for key in self._departments):
            raise ValueError("department identifiers must be non-empty")

    def dispatch(
        self,
        envelope: DepartmentTaskEnvelope,
        *,
        now: datetime | None = None,
    ) -> DepartmentDispatch:
        current = now or datetime.now(UTC)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        if envelope.schema_version != self.SUPPORTED_SCHEMA:
            raise ValueError(f"unsupported department task schema: {envelope.schema_version}")
        if envelope.status is not TaskStatus.QUEUED:
            raise ValueError(f"task status is not dispatchable: {envelope.status}")
        if envelope.expires_at <= current:
            raise ValueError("department task envelope has expired")

        orchestrator = self._departments.get(envelope.department_id)
        if orchestrator is None:
            raise ValueError(f"department is not registered: {envelope.department_id}")

        payload = envelope.payload
        unknown = set(payload) - {"objective", "instrument", "context"}
        if unknown:
            raise ValueError(f"unsupported task payload keys: {sorted(unknown)}")
        objective = payload.get("objective")
        context = payload.get("context", {})
        if not isinstance(objective, str) or not objective.strip():
            raise ValueError("payload.objective must be a non-empty string")
        if not isinstance(context, dict):
            raise ValueError("payload.context must be an object")
        instrument = payload.get("instrument")
        if instrument is not None and (not isinstance(instrument, str) or not instrument.strip()):
            raise ValueError("payload.instrument must be a non-empty string when supplied")

        task = AgentTask(
            task_id=envelope.task_id,
            objective=objective,
            instrument=instrument,
            context=context,
            created_at=envelope.created_at,
        )
        runs = orchestrator.run(task)
        return DepartmentDispatch(
            department_id=envelope.department_id,
            task_id=envelope.task_id,
            correlation_id=envelope.correlation_id,
            schema_version=envelope.schema_version,
            dispatched_at=current,
            runs=runs,
        )
