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



def test_registry_requires_passing_validation_and_minimum_samples_for_promotion(
    tmp_path,
):
    registry = StrategyRegistry(tmp_path / "strategy-registry.sqlite")
    registry.create_strategy(
        strategy_id="promotion-check",
        family="breakout",
        name="Promotion Check",
        definition={"window": 15},
    )
    failed_validation = StrategyPromotionEvidence(
        validation_passed=False,
        sample_count=100,
        minimum_sample_count=30,
        approval_id="approval-failed",
        approved_by="reviewer",
        evidence_sha256="b" * 64,
    )
    with pytest.raises(ValueError, match="passing validation"):
        registry.promote_to_active(
            strategy_id="promotion-check",
            version=1,
            evidence=failed_validation,
        )
    insufficient = StrategyPromotionEvidence(
        validation_passed=True,
        sample_count=29,
        minimum_sample_count=30,
        approval_id="approval-small-sample",
        approved_by="reviewer",
        evidence_sha256="c" * 64,
    )
    with pytest.raises(ValueError, match="sample threshold"):
        registry.promote_to_active(
            strategy_id="promotion-check",
            version=1,
            evidence=insufficient,
        )
    weak_policy = StrategyPromotionEvidence(
        validation_passed=True,
        sample_count=5,
        minimum_sample_count=5,
        approval_id="approval-weak-policy",
        approved_by="reviewer",
        evidence_sha256="d" * 64,
    )
    with pytest.raises(ValueError, match="sample threshold"):
        registry.promote_to_active(
            strategy_id="promotion-check",
            version=1,
            evidence=weak_policy,
        )
    assert registry.get_version("promotion-check", 1).status == "DRAFT"


def test_registry_promotion_persists_approval_and_definition_fingerprint(tmp_path):
    registry = StrategyRegistry(tmp_path / "strategy-registry.sqlite")
    draft = registry.create_strategy(
        strategy_id="promotion-audit",
        family="breakout",
        name="Promotion Audit",
        definition={"window": 15},
    )
    active = promote(registry, "promotion-audit", 1, "approval-audit-001")
    assert active.status == "ACTIVE"
    records = registry.promotion_records("promotion-audit")
    assert len(records) == 1
    assert records[0]["approval_id"] == "approval-audit-001"
    assert records[0]["definition_sha256"] == draft.definition_sha256
    assert records[0]["sample_count"] == 60
    assert records[0]["minimum_sample_count"] == 30
    assert records[0]["approved_by"] == "test-reviewer"
    assert records[0]["evidence_sha256"] == "a" * 64
    assert any(
        item["event_type"] == "PROMOTED_TO_ACTIVE"
        for item in registry.events("promotion-audit")
    )


def test_registry_promotion_rejects_reused_approval_id(tmp_path):
    registry = StrategyRegistry(tmp_path / "strategy-registry.sqlite")
    registry.create_strategy(
        strategy_id="promotion-duplicate",
        family="breakout",
        name="Promotion Duplicate",
        definition={"window": 15},
    )
    promote(registry, "promotion-duplicate", 1, "approval-unique")
    registry.add_version(
        strategy_id="promotion-duplicate",
        definition={"window": 20},
    )
    with pytest.raises(ValueError, match="already been used"):
        promote(registry, "promotion-duplicate", 2, "approval-unique")
    assert registry.get_version("promotion-duplicate", 2).status == "DRAFT"
