import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from akhand_arth.agent_manifest import (
    AgentManifest,
    is_runtime_eligible,
    migrate_legacy_catalogue,
    migrate_legacy_role,
    validate_manifest_catalogue,
)

CATALOGUE = Path(__file__).parents[1] / "config" / "agent_registry.json"


def legacy_role(**overrides):
    role = {
        "id": "AAP-001",
        "name": "Chief Orchestrator",
        "department": "Central Super Brain",
        "role": "chief orchestrator",
        "enabled": False,
        "permissions": {
            "market_data_read": True,
            "research_write": True,
            "strategy_propose": True,
            "risk_override": False,
            "broker_api_connect": False,
            "broker_order": False,
            "live_execution": False,
        },
    }
    return role | overrides


def test_full_disabled_catalogue_migrates_to_500_governed_manifests():
    manifests = migrate_legacy_catalogue(CATALOGUE)
    assert len(manifests) == 500
    assert len({item.agent_id for item in manifests}) == 500
    assert all(item.catalogue_enabled is False for item in manifests)
    assert all(item.runtime_enabled is False for item in manifests)
    assert all(item.evidence_status == "definition_only" for item in manifests)
    assert sum(item.permissions["paper_order"] for item in manifests) == 1
    assert next(item for item in manifests if item.agent_id == "AAP-321").permissions[
        "paper_order"
    ] is True


def test_migration_keeps_role_disabled_and_marks_missing_evidence():
    manifest = migrate_legacy_role(legacy_role())
    assert manifest.catalogue_enabled is False
    assert manifest.runtime_enabled is False
    assert manifest.evidence_status == "definition_only"
    assert manifest.cost_budget_usd == 0
    assert manifest.model_prompt_version == "UNASSIGNED"
    assert "PENDING_ROLE_SPECIFIC_TESTS" in manifest.test_case_ids
    assert manifest.permissions["broker_api_connect"] is False
    assert any("not yet assigned" in note for note in manifest.migration_notes)


def test_migration_rejects_enabled_legacy_record():
    with pytest.raises(ValueError, match="must remain disabled"):
        migrate_legacy_role(legacy_role(enabled=True))


@pytest.mark.parametrize(
    "permission",
    ["risk_override", "broker_api_connect", "broker_order", "live_execution"],
)
def test_migration_forces_privileged_permissions_off(permission):
    item = legacy_role(
        permissions=legacy_role()["permissions"] | {permission: True}
    )
    manifest = migrate_legacy_role(item)
    assert manifest.permissions[permission] is False


def test_manifest_rejects_privileged_permissions_when_validated_directly():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest["permissions"]["broker_api_connect"] = True
    with pytest.raises(ValidationError, match="broker_api_connect must be explicitly false"):
        AgentManifest.model_validate(manifest)


def test_paper_order_permission_is_reserved_for_simulator():
    research = migrate_legacy_role(legacy_role())
    assert research.permissions["paper_order"] is False
    simulator = migrate_legacy_role(
        legacy_role(
            id="AAP-321",
            name="Paper Execution Simulator",
            role="paper execution simulator",
        )
    )
    assert simulator.permissions["paper_order"] is True

    bad = simulator.model_dump()
    bad["agent_id"] = "AAP-001"
    with pytest.raises(ValidationError, match="paper_order may be true only"):
        AgentManifest.model_validate(bad)


def test_canonical_manifest_validation_rejects_missing_governance_fields():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest.pop("owner")
    with pytest.raises(ValidationError):
        validate_manifest_catalogue([manifest], expected_count=1)


def test_canonical_manifest_validation_rejects_duplicate_ids():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    with pytest.raises(ValueError, match="duplicate agent ids"):
        validate_manifest_catalogue([manifest, manifest], expected_count=2)


def test_manifest_schema_rejects_unknown_fields():
    manifest = migrate_legacy_role(legacy_role()).model_dump() | {"live_trading": True}
    with pytest.raises(ValidationError):
        AgentManifest.model_validate(manifest)


def test_definition_only_role_is_never_dispatchable_even_if_dependencies_look_ready():
    manifest = migrate_legacy_role(legacy_role())
    assert not is_runtime_eligible(
        manifest,
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
    )



def test_schema_rejects_runtime_activation_without_integration_evidence():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest["catalogue_enabled"] = True
    manifest["runtime_enabled"] = True
    with pytest.raises(ValidationError, match="integration-tested evidence"):
        AgentManifest.model_validate(manifest)


def test_schema_rejects_runtime_activation_without_catalogue_approval():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest["runtime_enabled"] = True
    with pytest.raises(ValidationError, match="requires catalogue_enabled"):
        AgentManifest.model_validate(manifest)


def test_runtime_gate_requires_catalogue_and_runtime_enablement():
    manifest = migrate_legacy_role(legacy_role()).model_copy(
        update={
            "catalogue_enabled": True,
            "runtime_enabled": True,
            "evidence_status": "integration_tested",
            "test_case_ids": ("AAP-001-TEST-01",),
            "model_prompt_version": "1.0.0",
            "cost_budget_usd": 1.0,
        }
    )
    assert is_runtime_eligible(
        manifest,
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
        external_provider=True,
    )
    assert not is_runtime_eligible(
        manifest.model_copy(update={"runtime_enabled": False}),
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
    )
    assert not is_runtime_eligible(
        manifest,
        worker_deployed=False,
        provider_ready=True,
        role_tests_passed=True,
    )
    assert not is_runtime_eligible(
        manifest,
        worker_deployed=True,
        provider_ready=False,
        role_tests_passed=True,
    )
    assert not is_runtime_eligible(
        manifest,
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=False,
    )
    assert not is_runtime_eligible(
        manifest.model_copy(update={"cost_budget_usd": 0.0}),
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
        external_provider=True,
    )


def test_catalogue_rejects_wrong_count_and_unbalanced_departments(tmp_path):
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    wrong_count = tmp_path / "wrong-count.json"
    wrong_count.write_text(json.dumps(data[:-1]), encoding="utf-8")
    with pytest.raises(ValueError, match="expected 500"):
        migrate_legacy_catalogue(wrong_count)

    data[0]["department"] = "Unknown Department"
    unbalanced = tmp_path / "unbalanced.json"
    unbalanced.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="departments are not the expected size"):
        migrate_legacy_catalogue(unbalanced)
