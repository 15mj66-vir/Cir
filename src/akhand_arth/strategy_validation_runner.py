"""Orchestrate independently implemented strategy validation runners.

The orchestrator never synthesizes market data, fills, metrics, or pass results.
Each phase adapter must return its own completed artifact and observation count.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal, Protocol

from .strategy_registry import StrategyRegistry
from .strategy_validation import (
    StrategyValidationEvidenceReport,
    StrategyValidationRun,
    build_strategy_validation_evidence,
)


ValidationPhase = Literal["BACKTEST", "FORWARD_TEST", "PAPER_TEST"]


@dataclass(frozen=True)
class ValidationExecutionResult:
    """Actual completed output supplied by one phase-specific execution adapter."""

    run_id: str
    passed: bool
    sample_count: int
    artifact: bytes
    dataset: bytes
    completed_at_utc: datetime


class StrategyValidationRunner(Protocol):
    """Contract implemented by a real backtest, forward-test, or paper runner."""

    def execute(
        self,
        *,
        strategy_id: str,
        strategy_version: int,
        strategy_definition: dict[str, object],
        dataset: bytes,
    ) -> ValidationExecutionResult:
        """Run the phase and return its real result artifact and dataset."""


@dataclass(frozen=True)
class StrategyValidationSuiteResult:
    report: StrategyValidationEvidenceReport
    runs: tuple[StrategyValidationRun, ...]


def _validate_execution_result(
    result: ValidationExecutionResult,
    *,
    phase: str,
    minimum_sample_count: int,
) -> None:
    if not isinstance(result, ValidationExecutionResult):
        raise ValueError(f"{phase} runner returned an unsupported result type")
    if not isinstance(result.run_id, str) or not result.run_id.strip():
        raise ValueError(f"{phase} runner returned a blank run ID")
    if result.passed is not True:
        raise ValueError(f"{phase} runner did not pass validation")
    if (
        isinstance(result.sample_count, bool)
        or not isinstance(result.sample_count, int)
        or result.sample_count < minimum_sample_count
    ):
        raise ValueError(f"{phase} runner sample count is below the required minimum")
    if not isinstance(result.artifact, bytes) or not result.artifact:
        raise ValueError(f"{phase} runner must return a non-empty result artifact")
    if not isinstance(result.dataset, bytes) or not result.dataset:
        raise ValueError(f"{phase} runner must return the exact non-empty dataset bytes")
    if (
        not isinstance(result.completed_at_utc, datetime)
        or result.completed_at_utc.tzinfo is None
        or result.completed_at_utc.utcoffset() is None
    ):
        raise ValueError(f"{phase} runner completion time must be timezone-aware")


def execute_strategy_validation_suite(
    registry: StrategyRegistry,
    *,
    strategy_id: str,
    strategy_version: int,
    dataset: bytes,
    backtest_runner: StrategyValidationRunner,
    forward_test_runner: StrategyValidationRunner,
    paper_test_runner: StrategyValidationRunner,
    minimum_sample_count_per_phase: int = 30,
) -> StrategyValidationSuiteResult:
    """Execute three independent adapters and build provenance-bound evidence.

    The dataset is passed unchanged to each adapter. Each adapter must return
    the exact dataset bytes it actually used; this enables the orchestrator to
    fingerprint that input rather than trusting an arbitrary hash string.
    """
    if not isinstance(dataset, bytes) or not dataset:
        raise ValueError("a non-empty, caller-supplied historical dataset is required")
    if (
        isinstance(minimum_sample_count_per_phase, bool)
        or not isinstance(minimum_sample_count_per_phase, int)
        or minimum_sample_count_per_phase < 30
    ):
        raise ValueError("minimum sample count per phase must be at least 30")

    version = registry.get_version(strategy_id, strategy_version)
    phases: tuple[tuple[ValidationPhase, StrategyValidationRunner], ...] = (
        ("BACKTEST", backtest_runner),
        ("FORWARD_TEST", forward_test_runner),
        ("PAPER_TEST", paper_test_runner),
    )
    runs: list[StrategyValidationRun] = []
    for phase, runner in phases:
        result = runner.execute(
            strategy_id=strategy_id,
            strategy_version=strategy_version,
            strategy_definition=version.definition,
            dataset=dataset,
        )
        _validate_execution_result(
            result,
            phase=phase,
            minimum_sample_count=minimum_sample_count_per_phase,
        )
        if result.dataset != dataset:
            raise ValueError(f"{phase} runner dataset does not match supplied dataset")
        completed = result.completed_at_utc.astimezone(UTC).isoformat()
        runs.append(
            StrategyValidationRun(
                phase=phase,
                strategy_id=strategy_id,
                strategy_version=strategy_version,
                definition_sha256=version.definition_sha256,
                run_id=result.run_id,
                passed=result.passed,
                sample_count=result.sample_count,
                artifact_sha256=hashlib.sha256(result.artifact).hexdigest(),
                dataset_sha256=hashlib.sha256(result.dataset).hexdigest(),
                completed_at_utc=completed,
            )
        )

    report = build_strategy_validation_evidence(
        registry,
        strategy_id=strategy_id,
        strategy_version=strategy_version,
        runs=tuple(runs),
        minimum_sample_count_per_phase=minimum_sample_count_per_phase,
    )
    return StrategyValidationSuiteResult(report=report, runs=tuple(runs))
