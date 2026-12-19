import json
from pathlib import Path

import pytest

from akhand_arth.agent_registry import (
    AgentDefinition,
    AgentRegistry,
    build_initial_registry,
    load_catalogue,
)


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



def test_registry_lookup_and_department_selection_edges():
    registry = build_initial_registry()
    with pytest.raises(KeyError):
        registry.get("not-registered")
    assert registry.cohort("not-a-department") == []
    with pytest.raises(ValueError, match="between 1 and 25"):
        registry.cohort("Risk Management", 0)

    grouped = AgentRegistry()
    grouped.register(AgentDefinition("risk-a", "Risk A", "risk", department="Risk"))
    grouped.register(AgentDefinition("risk-b", "Risk B", "risk", department="Risk"))
    grouped.register(AgentDefinition("market-a", "Market A", "market", department="Market"))
    assert [item.agent_id for item in grouped.cohort("Risk", 1)] == ["risk-a"]
    assert [item.agent_id for item in grouped.cohort("Risk", 5)] == ["risk-a", "risk-b"]


def _write_catalogue(tmp_path, mutate):
    data = json.loads(CATALOGUE.read_text(encoding="utf-8"))
    mutate(data)
    path = tmp_path / "catalogue.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_catalogue_rejects_wrong_role_count(tmp_path):
    path = _write_catalogue(tmp_path, lambda data: data.pop())
    with pytest.raises(ValueError, match="expected 500 roles"):
        load_catalogue(path)


def test_catalogue_rejects_enabled_role(tmp_path):
    path = _write_catalogue(tmp_path, lambda data: data[0].update(enabled=True))
    with pytest.raises(ValueError, match="must be disabled"):
        load_catalogue(path)


def test_catalogue_rejects_missing_or_unstated_permission(tmp_path):
    path = _write_catalogue(tmp_path, lambda data: data[0]["permissions"].pop("live_execution"))
    with pytest.raises(ValueError, match="prohibited or unstated"):
        load_catalogue(path)


def test_catalogue_rejects_unbalanced_departments(tmp_path):
    path = _write_catalogue(
        tmp_path,
        lambda data: data[0].update(department="A different department"),
    )
    with pytest.raises(ValueError, match="departments are not the expected size"):
        load_catalogue(path)
