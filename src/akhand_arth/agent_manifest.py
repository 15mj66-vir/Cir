"""Versioned governance manifest for registered specialist roles.

Legacy catalogue entries migrate to enabled, on-demand manifests.
Enablement does not claim runtime deployment.
Migration defaults are metadata placeholders, never runtime permissions or activation.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FORBIDDEN_PERMISSIONS = ("risk_override", "broker_order", "live_execution", "broker_api_connect")
PAPER_EXECUTOR_AGENT_ID = "AAP-321"


class AgentManifest(BaseModel):
    """Strict, versioned contract describing one specialist role."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    manifest_version: Literal["1.0"]
    agent_id: str = Field(pattern=r"^AAP-[0-9]{3}$")
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    role: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    input_schema_id: str = Field(min_length=1)
    output_schema_id: str = Field(min_length=1)
    dependencies: tuple[str, ...]
    cost_budget_usd: float = Field(ge=0)
    latency_budget_ms: int = Field(gt=0)
    test_case_ids: tuple[str, ...]
    model_prompt_version: str = Field(min_length=1)
    evidence_status: Literal[
        "definition_only", "synthetic_tested", "integration_tested", "operational"
    ]
    activation: Literal["on_demand"]
    enabled: Literal[True]
    permissions: dict[str, bool]
    requires_evidence: Literal[True]
    requires_independent_review: Literal[True]
    migration_notes: tuple[str, ...] = ()

    @field_validator("permissions")
    @classmethod
    def reject_privileged_permissions(cls, value: dict[str, bool]) -> dict[str, bool]:
        for permission in FORBIDDEN_PERMISSIONS:
            if value.get(permission) is not False:
                raise ValueError(f"{permission} must be explicitly false")
        if value.get("paper_order") not in (True, False):
            raise ValueError("paper_order must be explicitly false or true")
        return value

    @model_validator(mode="after")
    def scope_paper_order_to_simulator(self) -> AgentManifest:
        expected = self.agent_id == PAPER_EXECUTOR_AGENT_ID
        if self.permissions.get("paper_order") is not expected:
            raise ValueError(
                "paper_order may be true only for the dedicated Paper Execution Simulator"
            )
        return self


def migrate_legacy_role(item: dict[str, object]) -> AgentManifest:
    """Convert a legacy role to a safe, visibly incomplete v1 manifest.

    Roles are enabled in the catalogue, but runtime deployment and provider
    credentials remain separate. Zero external spend is permitted until an owner
    configures a budget. Generic test markers and unassigned prompt versions are
    deliberate migration warnings, not claims that role-specific tests exist.
    """
    required = ("id", "name", "department", "role", "enabled", "permissions")
    missing = [key for key in required if key not in item]
    if missing:
        raise ValueError(f"legacy role missing required fields: {', '.join(missing)}")
    if item["enabled"] is not True:
        raise ValueError(f"{item['id']} must be enabled in the catalogue")
    permissions = item["permissions"]
    if not isinstance(permissions, dict):
        raise ValueError(f"{item['id']} permissions must be an object")
    notes = (
        "owner derived from department; confirm accountable human owner",
        "zero external AI spend until a budget is explicitly configured",
        "role-specific test cases and prompt version are not yet assigned",
    )
    safe_permissions = {str(k): v is True for k, v in permissions.items()}
    # Credentials belong to the isolated broker adapter, never to agent workers.
    safe_permissions["broker_api_connect"] = False
    # Only the dedicated simulator can submit into the internal PaperBroker.
    safe_permissions["paper_order"] = str(item["id"]) == PAPER_EXECUTOR_AGENT_ID
    return AgentManifest(
        manifest_version="1.0",
        agent_id=str(item["id"]),
        name=str(item["name"]),
        department=str(item["department"]),
        role=str(item["role"]),
        owner=str(item["department"]),
        input_schema_id="agent-task.v1",
        output_schema_id="agent-finding.v1",
        dependencies=(),
        cost_budget_usd=0.0,
        latency_budget_ms=5000,
        test_case_ids=("PENDING_ROLE_SPECIFIC_TESTS",),
        model_prompt_version="UNASSIGNED",
        evidence_status="definition_only",
        activation="on_demand",
        enabled=True,
        permissions=safe_permissions,
        requires_evidence=True,
        requires_independent_review=True,
        migration_notes=notes,
    )


def validate_manifest_catalogue(
    items: list[dict[str, object]], *, expected_count: int = 500
) -> tuple[AgentManifest, ...]:
    """Strictly validate canonical v1 manifests and reject duplicate identities."""
    if len(items) != expected_count:
        raise ValueError(f"expected {expected_count} manifests, found {len(items)}")
    manifests = tuple(AgentManifest.model_validate(item) for item in items)
    ids = [manifest.agent_id for manifest in manifests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate agent ids in manifest catalogue")
    names = [manifest.name.casefold() for manifest in manifests]
    if len(names) != len(set(names)):
        raise ValueError("duplicate agent names in manifest catalogue")
    roles = [manifest.role.casefold() for manifest in manifests]
    if len(roles) != len(set(roles)):
        raise ValueError("duplicate agent roles in manifest catalogue")
    return manifests


def migrate_legacy_catalogue(
    path: str | Path, *, expected_count: int = 500
) -> tuple[AgentManifest, ...]:
    """Load all legacy entries, migrate them, and validate the complete result."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != expected_count:
        count = len(data) if isinstance(data, list) else "non-list"
        raise ValueError(f"expected {expected_count} legacy roles, found {count}")
    manifests = tuple(migrate_legacy_role(item) for item in data)
    ids = [manifest.agent_id for manifest in manifests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate agent ids in legacy catalogue")
    names = [manifest.name.casefold() for manifest in manifests]
    if len(names) != len(set(names)):
        raise ValueError("duplicate agent names in legacy catalogue")
    roles = [manifest.role.casefold() for manifest in manifests]
    if len(roles) != len(set(roles)):
        raise ValueError("duplicate agent roles in legacy catalogue")
    return manifests


def is_runtime_eligible(
    manifest: AgentManifest,
    *,
    worker_deployed: bool,
    provider_ready: bool,
    role_tests_passed: bool,
    external_provider: bool = False,
) -> bool:
    """Fail closed until the worker, provider and role-specific evidence are real."""
    if not manifest.enabled or not worker_deployed or not provider_ready or not role_tests_passed:
        return False
    if manifest.evidence_status not in {"integration_tested", "operational"}:
        return False
    if "PENDING_ROLE_SPECIFIC_TESTS" in manifest.test_case_ids:
        return False
    if manifest.model_prompt_version == "UNASSIGNED":
        return False
    if external_provider and manifest.cost_budget_usd <= 0:
        return False
    return True
