"""Fail-closed in-process routing for versioned department task envelopes.

This is a bounded adapter, not a durable queue or distributed worker service.
Only explicitly registered department orchestrators can receive tasks.
"""
from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from threading import Event, Thread

from .contracts import (
    AgentTask,
    Contract,
    DepartmentTaskEnvelope,
    TaskStatus,
)
from .department_orchestrators import DepartmentOrchestratorRegistry
from .department_output_access import ScopedDepartmentOutputAdapter
from .department_registry import (
    DEFAULT_DEPARTMENT_REGISTRY,
    TASK_DISPATCH,
    DepartmentRegistry,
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
        departments: dict[str, AdvisoryOrchestrator] | DepartmentOrchestratorRegistry,
        clock: Callable[[], datetime] | None = None,
        registry: DepartmentRegistry = DEFAULT_DEPARTMENT_REGISTRY,
        output_adapter: ScopedDepartmentOutputAdapter | None = None,
        output_credential: str | None = None,
        output_scopes: dict[str, str] | None = None,
    ) -> None:
        self._departments = (
            departments
            if isinstance(departments, DepartmentOrchestratorRegistry)
            else DepartmentOrchestratorRegistry(departments, departments=registry)
        )
        self._clock = clock or (lambda: datetime.now(UTC))
        self._registry = (
            self._departments.department_registry
            if isinstance(departments, DepartmentOrchestratorRegistry)
            else registry
        )
        self._output_adapter = output_adapter
        self._output_credential = output_credential
        self._output_scopes = dict(output_scopes or {})
        if (output_adapter is None) != (output_credential is None):
            raise ValueError("output adapter and workload credential must be configured together")
        if (
            output_adapter is not None
            and set(self._output_scopes) != set(self._departments.department_ids)
        ):
            raise ValueError("every registered department needs an explicit output scope")
        if not self._departments.department_ids:
            raise ValueError("at least one department must be registered")

    @property
    def registered_department_ids(self) -> frozenset[str]:
        """Department IDs this router can actually dispatch."""
        return self._departments.department_ids

    def current_time(self) -> datetime:
        """Return the router's configured timezone-aware clock value."""
        return self._clock()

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
        worker_id: str | None = None,
        allowed_department_ids: frozenset[str] | None = None,
    ) -> DepartmentDispatch | None:
        """Claim only tasks allowed to this worker; renew the lease during dispatch."""
        current = now or self._clock()
        claimable_department_ids = self._departments.department_ids
        if allowed_department_ids is not None:
            claimable_department_ids &= allowed_department_ids
        lease = store.claim_next(
            now=current,
            lease_seconds=lease_seconds,
            department_ids=claimable_department_ids,
        )
        if lease is None:
            return None

        envelope = lease.envelope
        stop_heartbeat = Event()
        heartbeat_errors: list[Exception] = []
        heartbeat: Thread | None = None
        if now is None:
            interval = max(0.1, min(lease_seconds / 3, 10.0))

            def keep_lease_alive() -> None:
                while not stop_heartbeat.wait(interval):
                    try:
                        store.renew_lease(
                            envelope.task_id,
                            lease_token=lease.lease_token,
                            lease_seconds=lease_seconds,
                            now=self._clock(),
                        )
                        if worker_id is not None:
                            store.record_worker_heartbeat(
                                worker_id,
                                claimable_department_ids,
                                status="running",
                                now=self._clock(),
                            )
                    except Exception as exc:
                        heartbeat_errors.append(exc)
                        stop_heartbeat.set()
                        return

            heartbeat = Thread(
                target=keep_lease_alive,
                name=f"department-lease-{envelope.task_id}",
                daemon=True,
            )
            heartbeat.start()

        try:
            result = self._dispatch(
                envelope, now=current, required_status=TaskStatus.RUNNING
            )
            stop_heartbeat.set()
            if heartbeat is not None:
                heartbeat.join()
            if heartbeat_errors:
                raise RuntimeError("department task lease heartbeat failed") from (
                    heartbeat_errors[0]
                )
            completion_time = self._clock() if now is None else now
            if self._output_adapter is not None and self._output_credential is not None:
                prepared = self._output_adapter.prepare(
                    workload_credential=self._output_credential,
                    principal_id=f"department-data-{envelope.department_id}",
                    department_id=envelope.department_id,
                    output_scope=self._output_scopes[envelope.department_id],
                    record_id=envelope.task_id,
                    payload=result.model_dump(mode="json"),
                    now=completion_time,
                )
                store.complete_with_output(
                    envelope.task_id,
                    prepared,
                    lease_token=lease.lease_token,
                    now=completion_time,
                )
            else:
                store.complete(
                    envelope.task_id,
                    result.model_dump(mode="json"),
                    lease_token=lease.lease_token,
                    now=completion_time,
                )
            return result
        except Exception as exc:
            stop_heartbeat.set()
            if heartbeat is not None:
                heartbeat.join()
            try:
                store.fail(
                    envelope.task_id,
                    f"{type(exc).__name__}: {exc}",
                    retry=True,
                    max_attempts=max_attempts,
                    lease_token=lease.lease_token,
                    now=self._clock() if now is None else now,
                )
            except ValueError:
                # A lost/expired lease must never be overwritten by this worker.
                pass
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

        self._registry.require_access(envelope.department_id, TASK_DISPATCH)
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
