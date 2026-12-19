"""Strict governance manifest for the disabled 500-role catalogue.

Catalogue entries are role descriptions, not deployed workers. Runtime eligibility
is a separate fail-closed decision that requires evidence and an assigned budget.
"""
from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

FORBIDDEN_PERMISSIONS = (
    "risk_override",
    "broker_api_connect",
    "broker_order",
    "live_execution",
)
PAPER_EXECUTOR_AGENT_ID = "AAP-321"


class AgentManifest(BaseModel):
    """Versioned, immutable governance contract for one specialist role."""

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    manifest_version: Literal["1.0"]
    agent_id: str = Field(pattern=r"^AAP-[0-9]{3}$")
    name: str = Field(min_length=1)
    department: str = Field(min_length=1)
    role: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    input_schema_id: str = Field(min_length=1)
    output_schema_id: str = Field(min_length=1)
    dependencies: tuple[str, ...] = ()
    cost_budget_usd: float = Field(ge=0)
    latency_budget_ms: int = Field(gt=0)
    test_case_ids: tuple[str, ...]
    model_prompt_version: str = Field(min_length=1)
    evidence_status: Literal[
        "definition_only", "synthetic_tested", "integration_tested", "operational"
    ]
    activation: Literal["on_demand"]
    catalogue_enabled: bool
    runtime_enabled: bool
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
    def validate_activation_evidence(self) -> AgentManifest:
        expected = self.agent_id == PAPER_EXECUTOR_AGENT_ID
        if self.permissions.get("paper_order") is not expected:
            raise ValueError("paper_order may be true only for AAP-321")
        if self.runtime_enabled and not self.catalogue_enabled:
            raise ValueError("runtime_enabled requires catalogue_enabled")
        if self.runtime_enabled:
            if self.evidence_status not in {"integration_tested", "operational"}:
                raise ValueError("runtime_enabled requires integration-tested evidence")
            if "PENDING_ROLE_SPECIFIC_TESTS" in self.test_case_ids:
                raise ValueError("runtime_enabled requires assigned role-specific tests")
            if self.model_prompt_version == "UNASSIGNED":
                raise ValueError("runtime_enabled requires an assigned prompt version")
        return self


def migrate_legacy_role(item: dict[str, object]) -> AgentManifest:
    """Migrate one disabled catalogue record into a safe, visibly incomplete manifest."""
    required = ("id", "name", "department", "role", "enabled", "permissions")
    missing = [key for key in required if key not in item]
    if missing:
        raise ValueError(f"legacy role missing required fields: {', '.join(missing)}")
    if item["enabled"] is not False:
        raise ValueError(f"{item['id']} must remain disabled until runtime evidence exists")
    permissions = item["permissions"]
    if not isinstance(permissions, dict):
        raise ValueError(f"{item['id']} permissions must be an object")

    safe_permissions = {str(key): value is True for key, value in permissions.items()}
    for permission in FORBIDDEN_PERMISSIONS:
        safe_permissions[permission] = False
    safe_permissions["paper_order"] = str(item["id"]) == PAPER_EXECUTOR_AGENT_ID
    notes = (
        "owner derived from department; confirm accountable human owner",
        "zero external AI spend until a budget is explicitly configured",
        "role-specific test cases and prompt version are not yet assigned",
        "catalogue entry is not a deployed runtime worker",
    )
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
        catalogue_enabled=False,
        runtime_enabled=False,
        permissions=safe_permissions,
        requires_evidence=True,
        requires_independent_review=True,
        migration_notes=notes,
    )


def validate_manifest_catalogue(
    items: list[dict[str, object]], *, expected_count: int = 500
) -> tuple[AgentManifest, ...]:
    """Strictly validate canonical manifests and reject duplicate identities."""
    if len(items) != expected_count:
        raise ValueError(f"expected {expected_count} manifests, found {len(items)}")
    manifests = tuple(AgentManifest.model_validate(item) for item in items)
    ids = [manifest.agent_id for manifest in manifests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate agent ids in manifest catalogue")
    return manifests


def migrate_legacy_catalogue(
    path: str | Path, *, expected_count: int = 500, per_department: int = 25
) -> tuple[AgentManifest, ...]:
    """Migrate and validate the canonical disabled 500-role registry."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list) or len(data) != expected_count:
        count = len(data) if isinstance(data, list) else "non-list"
        raise ValueError(f"expected {expected_count} legacy roles, found {count}")
    manifests = tuple(migrate_legacy_role(item) for item in data)
    ids = [manifest.agent_id for manifest in manifests]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate agent ids in legacy catalogue")
    sizes = Counter(manifest.department for manifest in manifests)
    if set(sizes.values()) != {per_department}:
        raise ValueError("departments are not the expected size")
    return manifests


def is_runtime_eligible(
    manifest: AgentManifest,
    *,
    worker_deployed: bool,
    provider_ready: bool,
    role_tests_passed: bool,
    external_provider: bool = False,
) -> bool:
    """Fail closed until catalogue, worker, provider and role evidence are approved."""
    if not manifest.catalogue_enabled or not manifest.runtime_enabled:
        return False
    if not worker_deployed or not provider_ready or not role_tests_passed:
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
