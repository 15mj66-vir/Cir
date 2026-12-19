import json
from pathlib import Path

import pytest

from akhand_arth.agent_registry import AgentDefinition, build_initial_registry, load_catalogue


def test_initial_registry_contains_three_specialists():
    registry = build_initial_registry()
    assert {a.agent_id for a in registry.list_enabled()} == {
        "market-intelligence", "microstructure", "risk-review"
    }


def test_duplicate_agent_ids_are_rejected():
    registry = build_initial_registry()
    with pytest.raises(ValueError):
        registry.register(AgentDefinition("risk-review", "Duplicate", "test"))


CATALOGUE = Path(__file__).parents[1] / "config" / "agent_registry.json"


def test_catalogue_has_500_disabled_roles():
    registry = load_catalogue(CATALOGUE)
    assert len(registry.list_all()) == 500
    assert registry.list_enabled() == []
    assert len(registry.cohort("Risk Management", 5)) == 5
    with pytest.raises(ValueError):
        registry.cohort("Risk Management", 26)


@pytest.mark.parametrize("permission", ["broker_order", "live_execution", "risk_override"])
def test_catalogue_rejects_dangerous_permissions(tmp_path, permission):
    data = json.loads(CATALOGUE.read_text())
    data[7]["permissions"][permission] = True
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_catalogue(path)
