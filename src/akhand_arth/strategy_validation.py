"""Build promotion evidence from independently completed validation runs.

This module verifies provenance and consistency of supplied run attestations. It
does not execute backtests, forward tests, or paper trades and never fabricates
market observations or test results.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal

from .strategy_registry import (
    StrategyPromotionEvidence,
    StrategyRegistry,
)


ValidationPhase = Literal["BACKTEST", "FORWARD_TEST", "PAPER_TEST"]


@dataclass(frozen=True)
class StrategyValidationRun:
    phase: ValidationPhase
    strategy_id: str
    strategy_version: int
    definition_sha256: str
    run_id: str
    passed: bool
    sample_count: int
    artifact_sha256: str
    dataset_sha256: str
    completed_at_utc: str


@dataclass(frozen=True)
class StrategyValidationEvidenceReport:
    strategy_id: str
    strategy_version: int
    definition_sha256: str
    validation_passed: bool
    total_sample_count: int
    minimum_sample_count_per_phase: int
    evidence_sha256: str
    run_ids: tuple[str, ...]
    phase_sample_counts: tuple[tuple[str, int], ...]


def _sha256(value: str, field_name: str) -> str:
    if (
        not isinstance(value, str)
        or len(value) != 64
        or any(char not in "0123456789abcdef" for char in value)
    ):
        raise ValueError(f"{field_name} must be a 64-character lowercase SHA-256")
    return value


def _completed_at(value: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(value)
    except (TypeError, ValueError) as exc:
        raise ValueError("validation completion timestamp is invalid") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError("validation completion timestamp must be timezone-aware")
    return parsed.astimezone(UTC)


def build_strategy_validation_evidence(
    registry: StrategyRegistry,
    *,
    strategy_id: str,
    strategy_version: int,
    runs: tuple[StrategyValidationRun, ...],
    minimum_sample_count_per_phase: int = 30,
) -> StrategyValidationEvidenceReport:
    """Validate a complete three-phase evidence set against a registry version."""
    if (
        isinstance(minimum_sample_count_per_phase, bool)
        or not isinstance(minimum_sample_count_per_phase, int)
        or minimum_sample_count_per_phase < 30
    ):
        raise ValueError("minimum sample count per phase must be at least 30")
    if not runs:
        raise ValueError("validation runs are required")

    registered = registry.get_version(strategy_id, strategy_version)
    required_phases = {"BACKTEST", "FORWARD_TEST", "PAPER_TEST"}
    by_phase: dict[str, StrategyValidationRun] = {}
    seen_run_ids: set[str] = set()

    for run in runs:
        if run.phase not in required_phases:
            raise ValueError(f"unsupported validation phase: {run.phase}")
        if run.phase in by_phase:
            raise ValueError(f"duplicate validation phase: {run.phase}")
        if run.strategy_id != strategy_id or run.strategy_version != strategy_version:
            raise ValueError("validation run strategy identity does not match target")
        if run.definition_sha256 != registered.definition_sha256:
            raise ValueError("validation run definition fingerprint does not match registry")
        if not isinstance(run.run_id, str) or not run.run_id.strip():
            raise ValueError("validation run ID cannot be blank")
        if run.run_id in seen_run_ids:
            raise ValueError("validation run IDs must be unique")
        seen_run_ids.add(run.run_id)
        if run.passed is not True:
            raise ValueError(f"{run.phase} validation did not pass")
        if (
            isinstance(run.sample_count, bool)
            or not isinstance(run.sample_count, int)
            or run.sample_count < minimum_sample_count_per_phase
        ):
            raise ValueError(
                f"{run.phase} sample count is below the required minimum"
            )
        _sha256(run.artifact_sha256, "artifact fingerprint")
        _sha256(run.dataset_sha256, "dataset fingerprint")
        _completed_at(run.completed_at_utc)
        by_phase[run.phase] = run

    missing = required_phases - set(by_phase)
    if missing:
        raise ValueError("missing validation phases: " + ", ".join(sorted(missing)))

    ordered = [by_phase[phase] for phase in sorted(required_phases)]
    payload = {
        "strategy_id": strategy_id,
        "strategy_version": strategy_version,
        "definition_sha256": registered.definition_sha256,
        "runs": [
            {
                "phase": run.phase,
                "run_id": run.run_id,
                "passed": run.passed,
                "sample_count": run.sample_count,
                "artifact_sha256": run.artifact_sha256,
                "dataset_sha256": run.dataset_sha256,
                "completed_at_utc": _completed_at(run.completed_at_utc).isoformat(),
            }
            for run in ordered
        ],
    }
    canonical = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
        allow_nan=False,
    )
    return StrategyValidationEvidenceReport(
        strategy_id=strategy_id,
        strategy_version=strategy_version,
        definition_sha256=registered.definition_sha256,
        validation_passed=True,
        total_sample_count=sum(run.sample_count for run in ordered),
        minimum_sample_count_per_phase=minimum_sample_count_per_phase,
        evidence_sha256=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        run_ids=tuple(run.run_id for run in ordered),
        phase_sample_counts=tuple(
            (run.phase, run.sample_count) for run in ordered
        ),
    )


def promotion_evidence_from_report(
    report: StrategyValidationEvidenceReport,
    *,
    approval_id: str,
    approved_by: str,
) -> StrategyPromotionEvidence:
    """Bind a verified report to an explicit human approval identity."""
    return StrategyPromotionEvidence(
        validation_passed=report.validation_passed,
        sample_count=report.total_sample_count,
        minimum_sample_count=report.minimum_sample_count_per_phase * 3,
        approval_id=approval_id,
        approved_by=approved_by,
        evidence_sha256=report.evidence_sha256,
    )
