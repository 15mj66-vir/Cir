"""Workload identity and scoped authorization for department services.

This policy layer is independent of HTTP credential authentication. The API
must bind authenticated credentials to one of these principal IDs before
exposing it to untrusted callers.
"""
from __future__ import annotations

from dataclasses import dataclass

from .department_registry import DepartmentRegistry

DATA_READ_PREFIX = "data.read:"

_FORBIDDEN_SCOPES = frozenset(
    {
        "broker.order.place",
        "broker.order.modify",
        "broker.order.cancel",
        "broker.live.execute",
        "trade.approve",
        "risk.override",
        "kill_switch.disable",
    }
)


@dataclass(frozen=True, slots=True)
class DepartmentPrincipal:
    principal_id: str
    department_ids: frozenset[str]
    scopes: frozenset[str]
    active: bool = True

    def __post_init__(self) -> None:
        if not self.principal_id.strip():
            raise ValueError("principal ID is required")
        if not self.department_ids:
            raise ValueError("a principal must be assigned to at least one department")
        forbidden = self.scopes & _FORBIDDEN_SCOPES
        if forbidden:
            raise ValueError(f"forbidden principal scopes: {sorted(forbidden)}")


class DepartmentAccessController:
    """Authorize a named workload against department state and least-privilege scopes."""

    def __init__(
        self,
        registry: DepartmentRegistry,
        principals: tuple[DepartmentPrincipal, ...],
    ) -> None:
        by_id = {principal.principal_id: principal for principal in principals}
        if len(by_id) != len(principals):
            raise ValueError("principal IDs must be unique")
        unknown = {
            department_id
            for principal in principals
            for department_id in principal.department_ids
            if registry.get(department_id) is None
        }
        if unknown:
            raise ValueError(f"principal references unknown departments: {sorted(unknown)}")
        self._registry = registry
        self._principals = by_id

    def authorize_input(
        self, principal_id: str, department_id: str, input_scope: str
    ) -> DepartmentPrincipal:
        """Authorize one declared department input scope, not a broad data category."""
        principal = self._principals.get(principal_id)
        if principal is None:
            raise PermissionError("unknown department principal")
        if not principal.active:
            raise PermissionError("department principal is inactive")
        if department_id not in principal.department_ids:
            raise PermissionError("principal is not assigned to this department")
        try:
            spec = self._registry.require_enabled(department_id)
        except ValueError as exc:
            raise PermissionError(str(exc)) from exc
        if input_scope not in spec.input_scopes:
            raise PermissionError(
                f"input scope is not declared for department: {input_scope}"
            )
        required = f"{DATA_READ_PREFIX}{input_scope}"
        if required not in principal.scopes:
            raise PermissionError(f"principal lacks scope: {required}")
        return principal

    def authorize_output(
        self, principal_id: str, department_id: str, output_scope: str
    ) -> DepartmentPrincipal:
        """Authorize one declared department output scope."""
        principal = self._principals.get(principal_id)
        if principal is None:
            raise PermissionError("unknown department principal")
        if not principal.active:
            raise PermissionError("department principal is inactive")
        if department_id not in principal.department_ids:
            raise PermissionError("principal is not assigned to this department")
        try:
            spec = self._registry.require_enabled(department_id)
        except ValueError as exc:
            raise PermissionError(str(exc)) from exc
        if output_scope not in spec.output_scopes:
            raise PermissionError(
                f"output scope is not declared for department: {output_scope}"
            )
        required = f"data.write:{output_scope}"
        if required not in principal.scopes:
            raise PermissionError(f"principal lacks scope: {required}")
        return principal

    def authorize(self, principal_id: str, department_id: str, scope: str) -> DepartmentPrincipal:
        principal = self._principals.get(principal_id)
        if principal is None:
            raise PermissionError("unknown department principal")
        if not principal.active:
            raise PermissionError("department principal is inactive")
        if department_id not in principal.department_ids:
            raise PermissionError("principal is not assigned to this department")
        try:
            self._registry.require_access(department_id, scope)
        except ValueError as exc:
            raise PermissionError(str(exc)) from exc
        if scope not in principal.scopes:
            raise PermissionError(f"principal lacks scope: {scope}")
        return principal


def default_department_access_controller(
    registry: DepartmentRegistry,
) -> DepartmentAccessController:
    """Return separated API and worker identities for the enabled research gateway."""
    principals = [
        DepartmentPrincipal(
            principal_id="department-api",
            department_ids=frozenset(registry.enabled_ids),
            scopes=frozenset({"task.submit", "task.read"}),
        ),
        DepartmentPrincipal(
            principal_id="department-worker",
            department_ids=frozenset({"core-research"}),
            scopes=frozenset({"task.dispatch", "finding.write"}),
        ),
        DepartmentPrincipal(
            principal_id="department-auditor",
            department_ids=frozenset(registry.enabled_ids),
            scopes=frozenset({"task.read"}),
        ),
    ]
    for department_id in registry.enabled_ids:
        spec = registry.get(department_id)
        principals.append(
            DepartmentPrincipal(
                principal_id=f"department-data-{department_id}",
                department_ids=frozenset({department_id}),
                scopes=frozenset(
                    {f"{DATA_READ_PREFIX}{scope}" for scope in spec.input_scopes}
                    | {f"data.write:{scope}" for scope in spec.output_scopes}
                ),
            )
        )
    return DepartmentAccessController(registry, tuple(principals))
