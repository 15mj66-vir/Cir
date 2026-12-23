from pathlib import Path

from akhand_arth.agent_manifest import migrate_legacy_catalogue


def test_all_500_registered_roles_are_enabled_and_safely_governed():
    root = Path(__file__).resolve().parents[1]
    manifests = migrate_legacy_catalogue(root / "config" / "agent_registry.json")
    assert len(manifests) == 500
    assert len({item.agent_id for item in manifests}) == 500
    assert len({item.name.casefold() for item in manifests}) == 500
    assert len({item.role.casefold() for item in manifests}) == 500
    assert all(item.enabled is True for item in manifests)
    assert all(item.evidence_status == "definition_only" for item in manifests)
    assert all(item.cost_budget_usd == 0 for item in manifests)
    assert all(
        item.permissions.get(permission) is False
        for item in manifests
        for permission in ("risk_override", "broker_order", "live_execution")
    )
    assert all(item.permissions.get("broker_api_connect") is False for item in manifests)
    assert {item.agent_id for item in manifests if item.permissions.get("paper_order") is True} == {
        "AAP-321"
    }
