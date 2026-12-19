import pytest

from akhand_arth.agent_registry import AgentDefinition, build_initial_registry


def test_initial_registry_contains_three_specialists():
    registry = build_initial_registry()
    assert {a.agent_id for a in registry.list_enabled()} == {
        "market-intelligence", "microstructure", "risk-review"
    }


def test_duplicate_agent_ids_are_rejected():
    registry = build_initial_registry()
    with pytest.raises(ValueError):
        registry.register(AgentDefinition("risk-review", "Duplicate", "test"))
