"""Durable, idempotent hand-offs across Market, Quant and Risk departments.

This orchestrator uses separate SQLite stores for task state and research artifacts.
Handlers are bounded by DepartmentDispatcher; no scheduler or execution path is created.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from datetime import UTC, datetime, timedelta
from typing import Any

from .contracts import DepartmentTaskEnvelope
from .department_workers import (
    DepartmentDispatcher,
    DepartmentWorkerSupervisor,
    TaskHandler,
)
from .research_artifacts import ResearchArtifact, ResearchArtifactStore
from .research_departments import (
    market_intelligence_handler,
    quant_research_handler,
    risk_guardian_handler,
)
from .sqlite_task_queue import SQLiteTaskQueue


def _stable_id(stage: str, correlation_id: str) -> str:
    digest = hashlib.sha256(correlation_id.encode("utf-8")).hexdigest()[:32]
    return f"{stage}-{digest}"


class ResearchDepartmentPipeline:
    """Build a dispatcher whose successful handlers persist then enqueue the next stage."""

    def __init__(
        self,
        queue: SQLiteTaskQueue,
        artifacts: ResearchArtifactStore,
        *,
        clock: Any = lambda: datetime.now(UTC),
        task_ttl: timedelta = timedelta(hours=2),
    ) -> None:
        if task_ttl <= timedelta(0):
            raise ValueError("task_ttl must be positive")
        self._queue = queue
        self._artifacts = artifacts
        self._clock = clock
        self._task_ttl = task_ttl

    def _envelope(self, task_id: str, department_id: str) -> DepartmentTaskEnvelope:
        envelope = self._queue.get_envelope(task_id, department_id=department_id)
        if envelope is None:
            raise ValueError("original task envelope is missing; refusing untraceable hand-off")
        return envelope

    def _artifact(
        self,
        *,
        artifact_id: str,
        correlation_id: str,
        department_id: str,
        source_refs: list[str],
        payload_factory: Any,
    ) -> ResearchArtifact:
        existing = self._artifacts.get(artifact_id)
        if existing is not None:
            if (
                existing.correlation_id != correlation_id
                or existing.department_id != department_id
                or existing.source_refs != source_refs
            ):
                raise ValueError("stored artifact scope or provenance does not match current task")
            return existing
        artifact = ResearchArtifact(
            artifact_id=artifact_id,
            correlation_id=correlation_id,
            department_id=department_id,
            source_refs=source_refs,
            created_at=self._clock(),
            payload=payload_factory(),
        )
        self._artifacts.put(artifact)
        return artifact

    def _enqueue_next(
        self,
        *,
        task_id: str,
        department_id: str,
        correlation_id: str,
        source_refs: list[str],
        payload: dict[str, Any],
        expires_at: datetime,
    ) -> None:
        now = self._clock()
        deadline = min(expires_at, now + self._task_ttl)
        if deadline <= now:
            raise ValueError("research pipeline task deadline has expired")
        existing = self._queue.get_envelope(task_id, department_id=department_id)
        if existing is not None:
            if (
                existing.correlation_id != correlation_id
                or existing.source_refs != source_refs[:100]
                or existing.payload != payload
            ):
                raise ValueError("stable downstream task ID was reused with different content")
            return
        self._queue.enqueue(
            DepartmentTaskEnvelope(
                task_id=task_id,
                department_id=department_id,
                correlation_id=correlation_id,
                source_refs=source_refs[:100],
                created_at=now,
                expires_at=deadline,
                payload=payload,
            )
        )

    def enqueue_market_task(
        self,
        *,
        task_id: str,
        correlation_id: str,
        market_input: Mapping[str, Any],
        source_refs: list[str],
        risk_request: Mapping[str, Any] | None = None,
        expires_at: datetime | None = None,
    ) -> bool:
        """Start a traceable pipeline run with explicit market evidence and risk inputs."""
        now = self._clock()
        source_ref = market_input.get("source_ref")
        if not isinstance(source_ref, str) or source_ref not in source_refs:
            raise ValueError("market input source_ref must be declared in the task envelope")
        if self._artifacts.list_correlation(correlation_id):
            raise ValueError(
                "correlation ID already has artifacts; use the original task for retry"
            )
        deadline = expires_at or (now + self._task_ttl)
        return self._queue.enqueue(
            DepartmentTaskEnvelope(
                task_id=task_id,
                department_id="market-intelligence",
                correlation_id=correlation_id,
                source_refs=source_refs,
                created_at=now,
                expires_at=deadline,
                payload={
                    "market_input": dict(market_input),
                    "risk_request": dict(risk_request) if risk_request is not None else None,
                },
            )
        )

    def market_handler(self, task_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        envelope = self._envelope(task_id, "market-intelligence")
        market_input = payload.get("market_input")
        if not isinstance(market_input, Mapping):
            raise ValueError("market_input object is required")
        source_ref = market_input.get("source_ref")
        if not isinstance(source_ref, str) or source_ref not in envelope.source_refs:
            raise ValueError("market input source_ref must be declared in the task envelope")
        risk_request = payload.get("risk_request")
        if risk_request is not None and not isinstance(risk_request, Mapping):
            raise ValueError("risk_request must be an object when supplied")
        artifact_id = _stable_id("market", envelope.correlation_id)
        artifact = self._artifact(
            artifact_id=artifact_id,
            correlation_id=envelope.correlation_id,
            department_id="market-intelligence",
            source_refs=envelope.source_refs,
            payload_factory=lambda: market_intelligence_handler(
                task_id, market_input, clock=self._clock
            ),
        )
        quant_task_id = _stable_id("quant-task", envelope.correlation_id)
        self._enqueue_next(
            task_id=quant_task_id,
            department_id="quant-research",
            correlation_id=envelope.correlation_id,
            source_refs=[*envelope.source_refs[:99], f"artifact://{artifact.artifact_id}"],
            payload={
                "market_artifact_id": artifact.artifact_id,
                "risk_request": dict(risk_request) if risk_request is not None else None,
            },
            expires_at=envelope.expires_at,
        )
        return {"artifact_id": artifact.artifact_id, "next_task_id": quant_task_id}

    def quant_handler(self, task_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        envelope = self._envelope(task_id, "quant-research")
        market_id = payload.get("market_artifact_id")
        if not isinstance(market_id, str) or not market_id:
            raise ValueError("market artifact reference is required")
        market_artifact = self._artifacts.get(market_id)
        if (
            market_artifact is None
            or market_artifact.correlation_id != envelope.correlation_id
            or market_artifact.department_id != "market-intelligence"
        ):
            raise ValueError("market artifact is missing or outside this correlation")
        artifact_id = _stable_id("quant", envelope.correlation_id)
        artifact = self._artifact(
            artifact_id=artifact_id,
            correlation_id=envelope.correlation_id,
            department_id="quant-research",
            source_refs=[*envelope.source_refs[:99], f"artifact://{market_id}"],
            payload_factory=lambda: quant_research_handler(
                task_id, {"market_finding": market_artifact.payload}
            ),
        )
        risk_task_id = _stable_id("risk-task", envelope.correlation_id)
        self._enqueue_next(
            task_id=risk_task_id,
            department_id="risk-guardian",
            correlation_id=envelope.correlation_id,
            source_refs=[
                *envelope.source_refs[:98],
                f"artifact://{market_id}",
                f"artifact://{artifact.artifact_id}",
            ],
            payload={
                "market_artifact_id": market_id,
                "quant_artifact_id": artifact.artifact_id,
                "risk_request": payload.get("risk_request"),
            },
            expires_at=envelope.expires_at,
        )
        return {"artifact_id": artifact.artifact_id, "next_task_id": risk_task_id}

    def risk_handler(self, task_id: str, payload: Mapping[str, Any]) -> dict[str, Any]:
        envelope = self._envelope(task_id, "risk-guardian")
        market_id = payload.get("market_artifact_id")
        quant_id = payload.get("quant_artifact_id")
        if not isinstance(market_id, str) or not isinstance(quant_id, str):
            raise ValueError("market and quant artifact references are required")
        market_artifact = self._artifacts.get(market_id)
        quant_artifact = self._artifacts.get(quant_id)
        for artifact, department in (
            (market_artifact, "market-intelligence"),
            (quant_artifact, "quant-research"),
        ):
            if (
                artifact is None
                or artifact.correlation_id != envelope.correlation_id
                or artifact.department_id != department
            ):
                raise ValueError(f"{department} artifact is missing or outside this correlation")
        artifact_id = _stable_id("risk", envelope.correlation_id)
        artifact = self._artifact(
            artifact_id=artifact_id,
            correlation_id=envelope.correlation_id,
            department_id="risk-guardian",
            source_refs=[
                *envelope.source_refs[:98],
                f"artifact://{market_id}",
                f"artifact://{quant_id}",
            ],
            payload_factory=lambda: risk_guardian_handler(
                task_id,
                {
                    "market_finding": market_artifact.payload,
                    "quant_finding": quant_artifact.payload,
                    "risk_request": payload.get("risk_request"),
                    "market_artifact_created_at": market_artifact.created_at.isoformat(),
                },
                clock=self._clock,
            ),
        )
        return {
            "artifact_id": artifact.artifact_id,
            "decision": artifact.payload["decision"],
            "requires_human_yes_no": artifact.payload["requires_human_yes_no"],
            "paper_only": artifact.payload["paper_only"],
        }

    def handlers(self) -> dict[str, TaskHandler]:
        return {
            "market-intelligence": self.market_handler,
            "quant-research": self.quant_handler,
            "risk-guardian": self.risk_handler,
        }

    def dead_letters(
        self,
        *,
        department_id: str | None = None,
        limit: int = 100,
    ):
        """List terminal failed tasks without exposing raw failure diagnostics."""
        return self._queue.dead_letters(
            department_id=department_id,
            limit=limit,
        )

    def audit_events(
        self,
        *,
        task_id: str | None = None,
        department_id: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, str | int | None]]:
        """Return bounded, metadata-only lifecycle audit events for this pipeline."""
        return self._queue.audit_events(
            task_id=task_id,
            department_id=department_id,
            limit=limit,
        )

    def worker_health_snapshot(self) -> dict[str, dict[str, int]]:
        """Return queue counts only for departments with real registered handlers."""
        counts = self._queue.counts_by_department()
        return {
            department_id: counts.get(
                department_id,
                {"queued": 0, "leased": 0, "succeeded": 0, "failed": 0, "expired": 0},
            )
            for department_id in self.handlers()
        }

    def dispatcher(self, *, worker_prefix: str = "research-pipeline") -> DepartmentDispatcher:
        return DepartmentDispatcher(
            self._queue,
            self.handlers(),
            worker_prefix=worker_prefix,
        )

    def supervisor(
        self,
        *,
        worker_prefix: str = "research-supervisor",
        lease_seconds: float = 30.0,
        idle_poll_seconds: float = 0.25,
        max_tasks_per_department: int = 1000,
    ) -> DepartmentWorkerSupervisor:
        """Build an opt-in bounded supervisor; callers must explicitly start it."""
        return DepartmentWorkerSupervisor(
            self._queue,
            self.handlers(),
            worker_prefix=worker_prefix,
            lease_seconds=lease_seconds,
            idle_poll_seconds=idle_poll_seconds,
            max_tasks_per_department=max_tasks_per_department,
        )
