"""Fail-closed in-process routing for versioned department task envelopes.

This is a bounded adapter, not a durable queue or distributed worker service.
Only explicitly registered department orchestrators can receive tasks.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from .contracts import (
    AgentTask,
    Contract,
    DepartmentTaskEnvelope,
    TaskStatus,
)
from .department_task_store import SqliteDepartmentTaskStore
from .orchestration import AdvisoryOrchestrator, AgentRun


class DepartmentDispatch(Contract):
    department_id: str
    task_id: str
    correlation_id: str
    schema_version: str
    source_refs: list[str]
    dispatched_at: datetime
    runs: list[AgentRun]


class DepartmentRouter:
    """Route only queued, unexpired v1.0 envelopes to explicitly registered teams."""

    SUPPORTED_SCHEMA = "1.0"

    def __init__(
        self,
        departments: dict[str, AdvisoryOrchestrator],
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._departments = dict(departments)
        self._clock = clock or (lambda: datetime.now(UTC))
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
        return self._dispatch(envelope, now=now, required_status=TaskStatus.QUEUED)

    def dispatch_next(
        self,
        store: SqliteDepartmentTaskStore,
        *,
        now: datetime | None = None,
        lease_seconds: int = 30,
        max_attempts: int = 3,
    ) -> DepartmentDispatch | None:
        """Claim one durable task, route it, and persist its advisory result."""
        current = now or self._clock()
        lease = store.claim_next(now=current, lease_seconds=lease_seconds)
        if lease is None:
            return None
        envelope = lease.envelope
        try:
            result = self._dispatch(
                envelope, now=current, required_status=TaskStatus.RUNNING
            )
            store.complete(
                envelope.task_id,
                result.model_dump(mode="json"),
                lease_token=lease.lease_token,
                now=now if now is not None else self._clock(),
            )
            return result
        except Exception as exc:
            store.fail(
                envelope.task_id,
                f"{type(exc).__name__}: {exc}",
                retry=True,
                max_attempts=max_attempts,
                lease_token=lease.lease_token,
                now=now if now is not None else self._clock(),
            )
            raise

    def _dispatch(
        self,
        envelope: DepartmentTaskEnvelope,
        *,
        now: datetime | None,
        required_status: TaskStatus,
    ) -> DepartmentDispatch:
        current = now or datetime.now(UTC)
        if current.tzinfo is None or current.utcoffset() is None:
            raise ValueError("now must be timezone-aware")
        if envelope.schema_version != self.SUPPORTED_SCHEMA:
            raise ValueError(f"unsupported department task schema: {envelope.schema_version}")
        if envelope.status is not required_status:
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
            source_refs=envelope.source_refs,
            dispatched_at=current,
            runs=runs,
        )
