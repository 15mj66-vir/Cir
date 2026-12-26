from datetime import UTC, datetime

import pytest

from akhand_arth.strategy_registry import StrategyPromotionEvidence, StrategyRegistry


def promote(registry, strategy_id, version, approval_id):
    return registry.promote_to_active(
        strategy_id=strategy_id,
        version=version,
        evidence=StrategyPromotionEvidence(
            validation_passed=True,
            sample_count=60,
            minimum_sample_count=30,
            approval_id=approval_id,
            approved_by="test-reviewer",
            evidence_sha256="a" * 64,
        ),
    )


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
    first_version = registry.get_version("nifty-orb", 1)
    assert first_version.definition["entry"]["window_minutes"] == 15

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
    promote(registry, "nifty-orb", 1, "approval-orb-v1")
    registry.add_version(strategy_id="nifty-orb", definition={"window": 20})
    promote(registry, "nifty-orb", 2, "approval-orb-v2")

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
    with pytest.raises(ValueError, match="direct activation is disabled"):
        registry.set_status(strategy_id="nifty-orb", version=1, status="ACTIVE")



def test_registry_detects_definition_tampering_against_stored_fingerprint(tmp_path):
    import sqlite3

    path = tmp_path / "strategy-registry.sqlite"
    registry = StrategyRegistry(path)
    registry.create_strategy(
        strategy_id="tamper-check",
        family="breakout",
        name="Tamper Check",
        definition={"window": 15},
    )
    with sqlite3.connect(path) as db:
        db.execute(
            "UPDATE strategy_versions SET definition_json = ? "
            "WHERE strategy_id = ? AND version = 1",
            ('{"window":30}', "tamper-check"),
        )
    with pytest.raises(ValueError, match="fingerprint mismatch"):
        registry.get_version("tamper-check", 1)
