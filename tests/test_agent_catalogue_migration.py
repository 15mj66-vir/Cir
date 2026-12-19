from pathlib import Path

from akhand_arth.agent_manifest import migrate_legacy_catalogue


def test_all_500_registered_roles_migrate_to_safe_versioned_manifests():
    root = Path(__file__).resolve().parents[1]
    manifests = migrate_legacy_catalogue(root / "config" / "agent_registry.json")
    assert len(manifests) == 500
    assert len({item.agent_id for item in manifests}) == 500
    assert all(item.enabled is False for item in manifests)
    assert all(item.evidence_status == "definition_only" for item in manifests)
    assert all(item.cost_budget_usd == 0 for item in manifests)
    assert all(
        item.permissions.get(permission) is False
        for item in manifests
        for permission in ("risk_override", "broker_order", "live_execution")
    )
