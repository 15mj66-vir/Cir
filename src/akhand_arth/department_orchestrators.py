"""Explicit registry of implemented department orchestrators.

A department catalogue entry is not an implementation. This registry binds only
real orchestrator instances to enabled department IDs and exposes that fact
without implying deployment health or validation readiness.
"""
from __future__ import annotations

from collections.abc import Mapping

from .department_registry import DEFAULT_DEPARTMENT_REGISTRY, DepartmentRegistry
from .orchestration import AdvisoryOrchestrator


class DepartmentOrchestratorRegistry:
    """Validated mapping from enabled department IDs to orchestrator instances."""

    def __init__(
        self,
        orchestrators: Mapping[str, AdvisoryOrchestrator] | None = None,
        *,
        departments: DepartmentRegistry = DEFAULT_DEPARTMENT_REGISTRY,
    ) -> None:
        self._departments = departments
        self._orchestrators: dict[str, AdvisoryOrchestrator] = {}
        for department_id, orchestrator in (orchestrators or {}).items():
            self.register(department_id, orchestrator)

    def register(
        self, department_id: str, orchestrator: AdvisoryOrchestrator
    ) -> None:
        """Register one implemented orchestrator for an enabled department."""
        if not isinstance(department_id, str) or not department_id.strip():
            raise ValueError("department identifier must be a non-empty string")
        self._departments.require_enabled(department_id)
        if not isinstance(orchestrator, AdvisoryOrchestrator):
            raise TypeError("orchestrator must be an AdvisoryOrchestrator")
        if department_id in self._orchestrators:
            raise ValueError(f"orchestrator already registered: {department_id}")
        if not orchestrator.agent_ids:
            raise ValueError(f"orchestrator has no agent runners: {department_id}")
        self._orchestrators[department_id] = orchestrator

    @property
    def department_registry(self) -> DepartmentRegistry:
        """Catalogue used to validate this implementation registry."""
        return self._departments

    def get(self, department_id: str) -> AdvisoryOrchestrator | None:
        return self._orchestrators.get(department_id)

    @property
    def department_ids(self) -> frozenset[str]:
        """IDs with concrete orchestrator instances registered in this process."""
        return frozenset(self._orchestrators)

    def snapshot(self) -> dict[str, dict[str, object]]:
        """Return implementation registration facts, not deployment readiness."""
        return {
            spec.department_id: {
                "enabled_for_intake": (
                    spec.department_id in self._departments.enabled_ids
                ),
                "orchestrator_registered": spec.department_id in self._orchestrators,
                "agent_runner_count": (
                    len(self._orchestrators[spec.department_id].agent_ids)
                    if spec.department_id in self._orchestrators
                    else 0
                ),
            }
            for spec in self._departments.departments
        }
