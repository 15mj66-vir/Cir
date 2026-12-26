from datetime import UTC, datetime

import pytest

from akhand_arth.strategy_registry import StrategyRegistry


def test_registry_creates_immutable_versions_and_persists_history(tmp_path):
    path = tmp_path / "strategy-registry.sqlite"
    registry = StrategyRegistry(path)
    first = registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY Opening Range Breakout",
        definition={"entry": {"window_minutes": 15}, "risk": {"mode": "fixed"}},
        created_at=datetime(2026, 12, 26, 9, 0, tzinfo=UTC),
    )
    assert first.version == 1
    assert first.status == "DRAFT"
    assert first.definition_sha256

    second = registry.add_version(
        strategy_id="nifty-orb",
        definition={"entry": {"window_minutes": 20}, "risk": {"mode": "fixed"}},
        created_at=datetime(2026, 12, 27, 9, 0, tzinfo=UTC),
    )
    assert second.version == 2
    assert second.status == "DRAFT"
    assert registry.get_version("nifty-orb", 1).definition["entry"]["window_minutes"] == 15

    reopened = StrategyRegistry(path)
    assert [item.version for item in reopened.list_versions("nifty-orb")] == [1, 2]


def test_registry_activation_retires_previous_active_version_with_events(tmp_path):
    registry = StrategyRegistry(tmp_path / "strategy-registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    registry.set_status(strategy_id="nifty-orb", version=1, status="ACTIVE")
    registry.add_version(strategy_id="nifty-orb", definition={"window": 20})
    registry.set_status(strategy_id="nifty-orb", version=2, status="ACTIVE")

    versions = registry.list_versions("nifty-orb")
    assert [item.status for item in versions] == ["RETIRED", "ACTIVE"]
    events = registry.events("nifty-orb")
    assert any(item["event_type"] == "STATUS_ACTIVE_TO_RETIRED" for item in events)
    assert any(item["event_type"] == "STATUS_DRAFT_TO_ACTIVE" for item in events)


def test_registry_rejects_duplicate_ids_invalid_definitions_and_reactivation(tmp_path):
    registry = StrategyRegistry(tmp_path / "strategy-registry.sqlite")
    registry.create_strategy(
        strategy_id="nifty-orb",
        family="breakout",
        name="NIFTY ORB",
        definition={"window": 15},
    )
    with pytest.raises(ValueError, match="already exists"):
        registry.create_strategy(
            strategy_id="nifty-orb",
            family="breakout",
            name="Duplicate",
            definition={"window": 15},
        )
    with pytest.raises(ValueError, match="finite JSON"):
        registry.add_version(
            strategy_id="nifty-orb",
            definition={"invalid": float("nan")},
        )
    registry.set_status(strategy_id="nifty-orb", version=1, status="RETIRED")
    with pytest.raises(ValueError, match="cannot be reactivated"):
        registry.set_status(strategy_id="nifty-orb", version=1, status="ACTIVE")
