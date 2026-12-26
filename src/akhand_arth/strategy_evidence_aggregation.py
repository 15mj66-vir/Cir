"""Deterministic, descriptive aggregation of strategy-registry evidence.

Counts preserve stage boundaries and failed/blocked outcomes. This module does
not rank strategies, infer profitability, or promote candidates.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import UTC, datetime
from typing import Any

from .strategy_registry import EvidenceStage, TestStatus


def aggregate_strategy_evidence(records: list[dict[str, Any]]) -> dict[str, Any]:
    """Aggregate validated registry evidence without combining unlike test stages.

    Each row must contain run_id, stage, outcome and timezone-aware created_at.
    Optional metrics and note are retained by the registry but are not averaged:
    their schemas and units are strategy-specific.
    """
    if not isinstance(records, list):
        raise ValueError("records must be a list")

    seen_run_ids: set[str] = set()
    stage_counts: Counter[str] = Counter()
    outcome_counts: Counter[str] = Counter()
    stage_outcomes: dict[str, Counter[str]] = defaultdict(Counter)
    latest_by_stage: dict[str, tuple[datetime, str, str]] = {}

    for record in records:
        if not isinstance(record, dict):
            raise ValueError("each evidence record must be an object")

        run_id = record.get("run_id")
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("run_id must be non-empty text")
        if run_id in seen_run_ids:
            raise ValueError(f"duplicate evidence run_id: {run_id}")
        seen_run_ids.add(run_id)

        try:
            stage = EvidenceStage(record.get("stage")).value
        except (TypeError, ValueError) as exc:
            raise ValueError("unknown evidence stage") from exc
        try:
            outcome = TestStatus(record.get("outcome")).value
        except (TypeError, ValueError) as exc:
            raise ValueError("unknown evidence outcome") from exc

        timestamp = record.get("created_at")
        if not isinstance(timestamp, str) or not timestamp.strip():
            raise ValueError("created_at must be timezone-aware ISO-8601 text")
        try:
            parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError("created_at must be timezone-aware ISO-8601 text") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError("created_at must be timezone-aware ISO-8601 text")
        parsed = parsed.astimezone(UTC)

        stage_counts[stage] += 1
        outcome_counts[outcome] += 1
        stage_outcomes[stage][outcome] += 1
        current = latest_by_stage.get(stage)
        candidate = (parsed, run_id, outcome)
        if current is None or candidate[:2] > current[:2]:
            latest_by_stage[stage] = candidate

    ordered_stages = sorted(stage_counts)
    ordered_outcomes = sorted(outcome_counts)
    return {
        "total_records": len(records),
        "unique_run_ids": len(seen_run_ids),
        "stage_counts": {stage: stage_counts[stage] for stage in ordered_stages},
        "outcome_counts": {outcome: outcome_counts[outcome] for outcome in ordered_outcomes},
        "stage_outcomes": {
            stage: {
                outcome: stage_outcomes[stage][outcome]
                for outcome in sorted(stage_outcomes[stage])
            }
            for stage in ordered_stages
        },
        "latest_by_stage": {
            stage: {
                "run_id": latest_by_stage[stage][1],
                "outcome": latest_by_stage[stage][2],
                "created_at": latest_by_stage[stage][0].isoformat(),
            }
            for stage in ordered_stages
        },
        "has_failed_evidence": outcome_counts["failed"] > 0,
        "has_blocked_evidence": outcome_counts["blocked"] > 0,
        "promotion_decision": "not_provided",
    }
