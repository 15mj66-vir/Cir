from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.strategy_registry import StrategyRegistry
from akhand_arth.strategy_validation import (
    StrategyValidationRun,
    build_strategy_validation_evidence,
    promotion_evidence_from_report,
)


def validation_runs(registry, *, strategy_id="orb", version=1):
    definition = registry.get_version(strategy_id, version).definition_sha256
    start = datetime(2026, 12, 1, tzinfo=UTC)
    return tuple(
        StrategyValidationRun(
            phase=phase,
            strategy_id=strategy_id,
            strategy_version=version,
            definition_sha256=definition,
            run_id=f"{phase.lower()}-run-001",
            passed=True,
            sample_count=35,
            artifact_sha256=(str(index + 1) * 64),
            dataset_sha256=(str(index + 4) * 64),
            completed_at_utc=(start + timedelta(days=index)).isoformat(),
        )
        for index, phase in enumerate(
            ("BACKTEST", "FORWARD_TEST", "PAPER_TEST")
        )
    )


def active_registry(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="orb",
        family="breakout",
        name="ORB",
        definition={"window": 15},
    )
    return registry


def test_validation_evidence_requires_all_three_phases_and_registry_fingerprint(
    tmp_path,
):
    registry = active_registry(tmp_path)
    runs = validation_runs(registry)
    report = build_strategy_validation_evidence(
        registry,
        strategy_id="orb",
        strategy_version=1,
        runs=runs,
    )
    assert report.validation_passed
    assert report.total_sample_count == 105
    assert report.run_ids == (
        "backtest-run-001",
        "forward_test-run-001",
        "paper_test-run-001",
    )
    assert len(report.evidence_sha256) == 64

    with pytest.raises(ValueError, match="missing validation phases"):
        build_strategy_validation_evidence(
            registry,
            strategy_id="orb",
            strategy_version=1,
            runs=runs[:2],
        )


def test_validation_evidence_rejects_failed_or_under_sampled_runs(tmp_path):
    registry = active_registry(tmp_path)
    runs = list(validation_runs(registry))
    runs[1] = StrategyValidationRun(
        **{**runs[1].__dict__, "passed": False}
    )
    with pytest.raises(ValueError, match="did not pass"):
        build_strategy_validation_evidence(
            registry,
            strategy_id="orb",
            strategy_version=1,
            runs=tuple(runs),
        )

    runs = list(validation_runs(registry))
    runs[2] = StrategyValidationRun(
        **{**runs[2].__dict__, "sample_count": 29}
    )
    with pytest.raises(ValueError, match="below the required minimum"):
        build_strategy_validation_evidence(
            registry,
            strategy_id="orb",
            strategy_version=1,
            runs=tuple(runs),
        )


def test_validation_evidence_rejects_stale_definition_and_bad_hash(tmp_path):
    registry = active_registry(tmp_path)
    runs = list(validation_runs(registry))
    runs[0] = StrategyValidationRun(
        **{**runs[0].__dict__, "definition_sha256": "0" * 64}
    )
    with pytest.raises(ValueError, match="fingerprint does not match"):
        build_strategy_validation_evidence(
            registry,
            strategy_id="orb",
            strategy_version=1,
            runs=tuple(runs),
        )

    runs = list(validation_runs(registry))
    runs[0] = StrategyValidationRun(
        **{**runs[0].__dict__, "artifact_sha256": "bad"}
    )
    with pytest.raises(ValueError, match="artifact fingerprint"):
        build_strategy_validation_evidence(
            registry,
            strategy_id="orb",
            strategy_version=1,
            runs=tuple(runs),
        )


def test_validation_report_can_be_bound_to_explicit_approval(tmp_path):
    registry = active_registry(tmp_path)
    report = build_strategy_validation_evidence(
        registry,
        strategy_id="orb",
        strategy_version=1,
        runs=validation_runs(registry),
    )
    evidence = promotion_evidence_from_report(
        report,
        approval_id="approval-123",
        approved_by="risk-committee",
    )
    assert evidence.validation_passed
    assert evidence.sample_count == 105
    assert evidence.minimum_sample_count == 90
    assert evidence.evidence_sha256 == report.evidence_sha256
    assert evidence.approval_id == "approval-123"
