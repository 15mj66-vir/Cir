"""Evidence-based readiness and health evaluation for the department catalogue.

Registry enablement means a department may accept and retain tasks. It does not
mean that a specialist service is deployed or operational.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Literal

from .department_registry import DepartmentRegistry, DepartmentSpec

ImplementationState = Literal["catalogued", "in_progress", "implemented"]
RuntimeHealth = Literal["unknown", "starting", "healthy", "degraded", "unavailable"]
ReadinessStatus = Literal[
    "intake_disabled",
    "implementation_pending",
    "orchestrator_pending",
    "permissions_pending",
    "validation_pending",
    "health_unverified",
    "heartbeat_stale",
    "degraded",
    "unavailable",
    "operational",
]


@dataclass(frozen=True, slots=True)
class DepartmentReadinessEvidence:
    """Observed implementation, permission, test and runtime evidence."""

    implementation_state: ImplementationState = "catalogued"
    orchestrator_registered: bool = False
    input_scopes_verified: bool = False
    output_scopes_verified: bool = False
    tests_passed: bool = False
    runtime_health: RuntimeHealth = "unknown"
    last_heartbeat_at: datetime | None = None

    def __post_init__(self) -> None:
        if self.implementation_state not in {"catalogued", "in_progress", "implemented"}:
            raise ValueError("invalid implementation_state")
        if self.runtime_health not in {
            "unknown", "starting", "healthy", "degraded", "unavailable"
        }:
            raise ValueError("invalid runtime_health")
        if self.last_heartbeat_at is not None and (
            self.last_heartbeat_at.tzinfo is None
            or self.last_heartbeat_at.utcoffset() is None
        ):
            raise ValueError("last_heartbeat_at must be timezone-aware")


@dataclass(frozen=True, slots=True)
class DepartmentReadiness:
    department_id: str
    name: str
    enabled_for_intake: bool
    implementation_state: ImplementationState
    orchestrator_registered: bool
    input_scopes_verified: bool
    output_scopes_verified: bool
    tests_passed: bool
    runtime_health: RuntimeHealth
    last_heartbeat_at: datetime | None
    status: ReadinessStatus
    blockers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class DepartmentReadinessReport:
    generated_at: datetime
    total_departments: int
    enabled_departments: int
    operational_departments: int
    departments: tuple[DepartmentReadiness, ...]


def evaluate_department_readiness(
    spec: DepartmentSpec,
    evidence: DepartmentReadinessEvidence,
    *,
    now: datetime,
    heartbeat_max_age_seconds: int = 60,
) -> DepartmentReadiness:
    """Evaluate operational readiness; never equate registry enablement with health."""
    if now.tzinfo is None or now.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    if heartbeat_max_age_seconds < 1:
        raise ValueError("heartbeat_max_age_seconds must be positive")

    blockers: list[str] = []
    status: ReadinessStatus
    heartbeat = evidence.last_heartbeat_at

    if not spec.enabled:
        blockers.append("department is not enabled for intake")
        status = "intake_disabled"
    elif evidence.implementation_state != "implemented":
        blockers.append("department implementation is not complete")
        status = "implementation_pending"
    elif not evidence.orchestrator_registered:
        blockers.append("no operational orchestrator is registered")
        status = "orchestrator_pending"
    elif not evidence.input_scopes_verified or not evidence.output_scopes_verified:
        blockers.append("input/output data scopes are not fully verified")
        status = "permissions_pending"
    elif not evidence.tests_passed:
        blockers.append("department validation tests have not passed")
        status = "validation_pending"
    elif evidence.runtime_health == "degraded":
        blockers.append("runtime health is degraded")
        status = "degraded"
    elif evidence.runtime_health == "unavailable":
        blockers.append("runtime is unavailable")
        status = "unavailable"
    elif evidence.runtime_health != "healthy" or heartbeat is None:
        blockers.append("healthy runtime heartbeat has not been observed")
        status = "health_unverified"
    elif heartbeat > now:
        blockers.append("runtime heartbeat timestamp is in the future")
        status = "health_unverified"
    elif now - heartbeat > timedelta(seconds=heartbeat_max_age_seconds):
        blockers.append("runtime heartbeat is stale")
        status = "heartbeat_stale"
    else:
        status = "operational"

    return DepartmentReadiness(
        department_id=spec.department_id,
        name=spec.name,
        enabled_for_intake=spec.enabled,
        implementation_state=evidence.implementation_state,
        orchestrator_registered=evidence.orchestrator_registered,
        input_scopes_verified=evidence.input_scopes_verified,
        output_scopes_verified=evidence.output_scopes_verified,
        tests_passed=evidence.tests_passed,
        runtime_health=evidence.runtime_health,
        last_heartbeat_at=heartbeat,
        status=status,
        blockers=tuple(blockers),
    )


def build_department_readiness_report(
    registry: DepartmentRegistry,
    evidence_by_department: dict[str, DepartmentReadinessEvidence] | None = None,
    *,
    now: datetime | None = None,
    heartbeat_max_age_seconds: int = 60,
) -> DepartmentReadinessReport:
    """Build a complete 20-department report; missing evidence fails closed."""
    generated_at = now or datetime.now(UTC)
    if generated_at.tzinfo is None or generated_at.utcoffset() is None:
        raise ValueError("now must be timezone-aware")
    evidence = evidence_by_department or {}
    unknown = set(evidence) - {spec.department_id for spec in registry.departments}
    if unknown:
        raise ValueError(f"readiness evidence references unknown departments: {sorted(unknown)}")

    rows = tuple(
        evaluate_department_readiness(
            spec,
            evidence.get(spec.department_id, DepartmentReadinessEvidence()),
            now=generated_at,
            heartbeat_max_age_seconds=heartbeat_max_age_seconds,
        )
        for spec in registry.departments
    )
    return DepartmentReadinessReport(
        generated_at=generated_at,
        total_departments=len(rows),
        enabled_departments=sum(row.enabled_for_intake for row in rows),
        operational_departments=sum(row.status == "operational" for row in rows),
        departments=rows,
    )
