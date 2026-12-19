import pytest
from pydantic import ValidationError

from akhand_arth.agent_manifest import (
    AgentManifest,
    is_runtime_eligible,
    migrate_legacy_role,
    validate_manifest_catalogue,
)


def legacy_role(**overrides):
    role = {
        "id": "AAP-001",
        "name": "Chief Orchestrator",
        "department": "Central Super Brain",
        "role": "chief orchestrator",
        "enabled": True,
        "permissions": {
            "market_data_read": True,
            "research_write": True,
            "strategy_propose": True,
            "risk_override": False,
            "broker_api_connect": True,
            "paper_order": True,
            "broker_order": False,
            "live_execution": False,
        },
    }
    return role | overrides


def test_legacy_migration_is_enabled_for_on_demand_work_and_marks_unknowns():
    manifest = migrate_legacy_role(legacy_role())
    assert manifest.enabled is True
    assert manifest.evidence_status == "definition_only"
    assert manifest.cost_budget_usd == 0
    assert manifest.model_prompt_version == "UNASSIGNED"
    assert any("not yet assigned" in note for note in manifest.migration_notes)


@pytest.mark.parametrize("permission", ["risk_override", "broker_order", "live_execution"])
def test_manifest_rejects_privileged_permissions(permission):
    with pytest.raises(ValidationError, match=f"{permission} must be explicitly false"):
        migrate_legacy_role(
            legacy_role(permissions=legacy_role()["permissions"] | {permission: True})
        )


def test_manifest_rejects_disabled_legacy_role():
    with pytest.raises(ValueError, match="must be enabled"):
        migrate_legacy_role(legacy_role(enabled=False))


def test_canonical_manifest_validation_rejects_missing_governance_fields():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest.pop("owner")
    with pytest.raises(ValidationError):
        validate_manifest_catalogue([manifest], expected_count=1)


def test_canonical_manifest_validation_rejects_duplicate_ids():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    with pytest.raises(ValueError, match="duplicate agent ids"):
        validate_manifest_catalogue([manifest, manifest], expected_count=2)



@pytest.mark.parametrize(
    "field, message",
    [("name", "duplicate agent names"), ("role", "duplicate agent roles")],
)
def test_canonical_catalogue_rejects_duplicate_human_labels(field, message):
    first = migrate_legacy_role(legacy_role()).model_dump()
    second_role = legacy_role(id="AAP-002", name="Another Specialist", role="another specialist")
    second = migrate_legacy_role(second_role).model_dump()
    second[field] = first[field]
    with pytest.raises(ValueError, match=message):
        validate_manifest_catalogue([first, second], expected_count=2)


def test_manifest_schema_rejects_unknown_fields():
    manifest = migrate_legacy_role(legacy_role()).model_dump() | {"live_trading": True}
    with pytest.raises(ValidationError):
        AgentManifest.model_validate(manifest)


def test_migration_removes_broker_credentials_from_every_agent():
    manifest = migrate_legacy_role(legacy_role())
    assert manifest.permissions["broker_api_connect"] is False


def test_paper_order_is_reserved_for_the_dedicated_simulator():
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


def test_manifest_rejects_broker_api_credentials_for_agent_workers():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest["permissions"]["broker_api_connect"] = True
    with pytest.raises(ValidationError, match="broker_api_connect must be explicitly false"):
        AgentManifest.model_validate(manifest)


def test_manifest_rejects_paper_order_for_non_simulator_role():
    manifest = migrate_legacy_role(legacy_role()).model_dump()
    manifest["permissions"]["paper_order"] = True
    with pytest.raises(ValidationError, match="paper_order may be true only"):
        AgentManifest.model_validate(manifest)



def test_definition_only_role_is_never_dispatchable():
    manifest = migrate_legacy_role(legacy_role())
    assert not is_runtime_eligible(
        manifest,
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
    )


def test_runtime_dispatch_requires_all_evidence_and_provider_budget():
    manifest = migrate_legacy_role(legacy_role()).model_copy(
        update={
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
    zero_budget = manifest.model_copy(update={"cost_budget_usd": 0.0})
    assert not is_runtime_eligible(
        zero_budget,
        worker_deployed=True,
        provider_ready=True,
        role_tests_passed=True,
        external_provider=True,
    )
