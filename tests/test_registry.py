import json
from pathlib import Path

import pytest

from akhand_arth.agent_registry import AgentDefinition, build_initial_registry, load_catalogue


def test_initial_registry_contains_three_specialists():
    registry = build_initial_registry()
    assert {a.agent_id for a in registry.list_enabled()} == {
        "market-intelligence",
        "microstructure",
        "risk-review",
    }


def test_duplicate_agent_ids_are_rejected():
    registry = build_initial_registry()
    with pytest.raises(ValueError):
        registry.register(AgentDefinition("risk-review", "Duplicate", "test"))


CATALOGUE = Path(__file__).parents[1] / "config" / "agent_registry.json"


def test_catalogue_has_500_enabled_definitions_but_no_deployed_workers():
    registry = load_catalogue(CATALOGUE)
    assert len(registry.list_all()) == 500
    assert all(agent.catalogue_enabled for agent in registry.list_all())
    assert registry.list_enabled() == []
    candidates = registry.cohort("Risk Management", 5)
    assert len(candidates) == 5
    assert all(not agent.enabled for agent in candidates)
    with pytest.raises(ValueError):
        registry.cohort("Risk Management", 26)


@pytest.mark.parametrize(
    "permission",
    ["broker_api_connect", "broker_order", "live_execution", "risk_override", "paper_order"],
)
def test_catalogue_rejects_dangerous_permissions(tmp_path, permission):
    data = json.loads(CATALOGUE.read_text())
    data[7]["permissions"][permission] = True
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        load_catalogue(path)


def test_catalogue_rejects_disabled_role_definition(tmp_path):
    data = json.loads(CATALOGUE.read_text())
    data[0]["enabled"] = False
    path = tmp_path / "disabled.json"
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="enabled in the role catalogue"):
        load_catalogue(path)
