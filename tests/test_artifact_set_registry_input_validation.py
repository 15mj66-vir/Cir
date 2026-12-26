from __future__ import annotations

from datetime import UTC, date, datetime, timedelta

import pytest

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from akhand_arth.historical_artifact_set_registry import HistoricalArtifactSetRegistry

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def registries(tmp_path):
    return (
        CertificationEvidenceRegistry(tmp_path / "evidence.db"),
        HistoricalArtifactSetRegistry(tmp_path / "sets.db"),
    )


def record_set(sets, evidence, **overrides):
    args = {
        "set_id": "input-validation",
        "component_evidence_ids": ["missing-a", "missing-b"],
        "expected_sessions": {"NIFTY": [date(2026, 1, 5)]},
        "expires_at": NOW + timedelta(days=1),
    }
    args.update(overrides)
    return sets.record_set(evidence, **args)


def test_artifact_set_registry_rejects_wrong_evidence_registry(tmp_path):
    _, sets = registries(tmp_path)
    with pytest.raises(ValueError, match="CertificationEvidenceRegistry"):
        record_set(sets, object())


@pytest.mark.parametrize("set_id", ["", " ", None, 7])
def test_artifact_set_registry_rejects_invalid_set_id(tmp_path, set_id):
    evidence, sets = registries(tmp_path)
    with pytest.raises(ValueError, match="set_id"):
        record_set(sets, evidence, set_id=set_id)


@pytest.mark.parametrize(
    "component_ids",
    [
        "not-a-sequence-of-ids",
        [],
        ["only-one"],
        ["same", "same"],
        ["valid", ""],
        ["valid", None],
    ],
)
def test_artifact_set_registry_rejects_invalid_component_ids(tmp_path, component_ids):
    evidence, sets = registries(tmp_path)
    with pytest.raises(ValueError, match="component evidence IDs"):
        record_set(sets, evidence, component_evidence_ids=component_ids)


def test_artifact_set_registry_rejects_naive_expiry_and_missing_session_map(tmp_path):
    evidence, sets = registries(tmp_path)
    with pytest.raises(ValueError, match="timezone-aware"):
        record_set(sets, evidence, expires_at=datetime(2026, 12, 28, 12, 0))
    with pytest.raises(ValueError, match="expected exchange sessions"):
        record_set(sets, evidence, expected_sessions={})


@pytest.mark.parametrize(
    ("session_map", "message"),
    [
        ({"": [date(2026, 1, 5)]}, "symbols"),
        ({"NIFTY": "2026-01-05"}, "sequence"),
        ({"NIFTY": []}, "contain dates"),
        ({"NIFTY": ["2026-01-05"]}, "contain dates"),
        ({"NIFTY": [date(2026, 1, 5), date(2026, 1, 5)]}, "duplicates"),
    ],
)
def test_artifact_set_registry_rejects_invalid_expected_sessions(
    tmp_path, session_map, message
):
    evidence, sets = registries(tmp_path)
    with pytest.raises(ValueError, match=message):
        record_set(sets, evidence, expected_sessions=session_map)


def test_artifact_set_registry_requires_certified_components_and_valid_digest(tmp_path):
    evidence, sets = registries(tmp_path)
    evidence.record({
        "certification_id": "blocked-component",
        "status": "blocked",
        "research_only": True,
        "live_trading_enabled": False,
    })
    with pytest.raises(ValueError, match="missing or not certified"):
        record_set(
            sets,
            evidence,
            component_evidence_ids=["blocked-component", "absent-component"],
        )

    evidence.record({
        "certification_id": "bad-digest-component",
        "status": "certified_for_research",
        "research_only": True,
        "live_trading_enabled": False,
        "dataset_sha256": "short",
    })
    with pytest.raises(ValueError, match="no dataset digest"):
        record_set(
            sets,
            evidence,
            component_evidence_ids=["bad-digest-component", "absent-component"],
        )


def test_artifact_set_registry_get_set_and_empty_chain_are_stable(tmp_path):
    _, sets = registries(tmp_path)
    assert sets.get_set("not-present") is None
    assert sets.verify_chain()["status"] == "verified"
    with pytest.raises(ValueError, match="set_id"):
        sets.get_set(" ")
