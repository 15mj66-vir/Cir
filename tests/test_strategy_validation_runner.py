from datetime import UTC, datetime

import pytest

from akhand_arth.strategy_registry import StrategyRegistry
from akhand_arth.strategy_validation_runner import (
    ValidationExecutionResult,
    execute_strategy_validation_suite,
)


class StubRunner:
    def __init__(self, run_id, *, passed=True, sample_count=35, dataset=None):
        self.run_id = run_id
        self.passed = passed
        self.sample_count = sample_count
        self.dataset = dataset
        self.received = None

    def execute(
        self,
        *,
        strategy_id,
        strategy_version,
        strategy_definition,
        dataset,
    ):
        self.received = (
            strategy_id,
            strategy_version,
            strategy_definition,
            dataset,
        )
        return ValidationExecutionResult(
            run_id=self.run_id,
            passed=self.passed,
            sample_count=self.sample_count,
            artifact=f"real-result:{self.run_id}".encode(),
            dataset=self.dataset if self.dataset is not None else dataset,
            completed_at_utc=datetime(2026, 12, 26, tzinfo=UTC),
        )


def make_registry(tmp_path):
    registry = StrategyRegistry(tmp_path / "registry.sqlite")
    registry.create_strategy(
        strategy_id="orb",
        family="breakout",
        name="Opening Range Breakout",
        definition={"entry": "range_break", "window_minutes": 15},
    )
    return registry


def test_suite_calls_all_three_adapters_and_hashes_actual_artifacts(tmp_path):
    registry = make_registry(tmp_path)
    dataset = b"caller-supplied historical bars: timestamp,open,high,low,close,volume"
    runners = (
        StubRunner("backtest-001"),
        StubRunner("forward-001"),
        StubRunner("paper-001"),
    )
    result = execute_strategy_validation_suite(
        registry,
        strategy_id="orb",
        strategy_version=1,
        dataset=dataset,
        backtest_runner=runners[0],
        forward_test_runner=runners[1],
        paper_test_runner=runners[2],
    )

    assert result.report.validation_passed is True
    assert result.report.total_sample_count == 105
    assert tuple(run.phase for run in result.runs) == (
        "BACKTEST",
        "FORWARD_TEST",
        "PAPER_TEST",
    )
    assert all(runner.received[3] == dataset for runner in runners)
    assert all(len(run.artifact_sha256) == 64 for run in result.runs)
    assert all(run.dataset_sha256 == result.runs[0].dataset_sha256 for run in result.runs)


def test_suite_fails_closed_when_any_phase_fails(tmp_path):
    registry = make_registry(tmp_path)
    runners = (
        StubRunner("backtest-001"),
        StubRunner("forward-001", passed=False),
        StubRunner("paper-001"),
    )
    with pytest.raises(ValueError, match="FORWARD_TEST runner did not pass"):
        execute_strategy_validation_suite(
            registry,
            strategy_id="orb",
            strategy_version=1,
            dataset=b"actual test dataset",
            backtest_runner=runners[0],
            forward_test_runner=runners[1],
            paper_test_runner=runners[2],
        )


def test_suite_rejects_runner_using_different_dataset_bytes(tmp_path):
    registry = make_registry(tmp_path)
    runners = (
        StubRunner("backtest-001"),
        StubRunner("forward-001", dataset=b"different dataset"),
        StubRunner("paper-001"),
    )
    with pytest.raises(ValueError, match="dataset does not match"):
        execute_strategy_validation_suite(
            registry,
            strategy_id="orb",
            strategy_version=1,
            dataset=b"actual test dataset",
            backtest_runner=runners[0],
            forward_test_runner=runners[1],
            paper_test_runner=runners[2],
        )


def test_suite_rejects_insufficient_samples_and_empty_dataset(tmp_path):
    registry = make_registry(tmp_path)
    runners = (
        StubRunner("backtest-001", sample_count=29),
        StubRunner("forward-001"),
        StubRunner("paper-001"),
    )
    with pytest.raises(ValueError, match="sample count"):
        execute_strategy_validation_suite(
            registry,
            strategy_id="orb",
            strategy_version=1,
            dataset=b"actual test dataset",
            backtest_runner=runners[0],
            forward_test_runner=runners[1],
            paper_test_runner=runners[2],
        )
    with pytest.raises(ValueError, match="non-empty"):
        execute_strategy_validation_suite(
            registry,
            strategy_id="orb",
            strategy_version=1,
            dataset=b"",
            backtest_runner=runners[0],
            forward_test_runner=runners[1],
            paper_test_runner=runners[2],
        )
