"""Compare historical market bars across sources without choosing a winner."""
from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

_FIELDS = ("open", "high", "low", "close", "volume")


def reconcile_historical_sources(
    sources: Mapping[str, Sequence[Mapping[str, Any]]],
    *,
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Compare timestamp-aligned records from multiple named sources.

    No source is treated as authoritative and no replacement/averaging is
    performed. Missing records, duplicate timestamps, malformed fields and
    cross-source value conflicts are surfaced for downstream review.
    """
    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("sources must contain at least two named sources")
    if (
        isinstance(absolute_tolerance, bool)
        or not isinstance(absolute_tolerance, (int, float))
        or not math.isfinite(absolute_tolerance)
        or absolute_tolerance < 0
    ):
        raise ValueError("absolute_tolerance must be a finite non-negative number")

    issues: list[dict[str, Any]] = []
    normalized: dict[str, dict[datetime, dict[str, float]]] = {}
    source_ids: list[str] = []

    for source_id, rows in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if source_id in normalized:
            raise ValueError(f"duplicate source identifier: {source_id}")
        if isinstance(rows, (str, bytes)) or not isinstance(rows, Sequence):
            raise ValueError(f"records for source {source_id} must be a sequence")
        source_ids.append(source_id)
        indexed: dict[datetime, dict[str, float]] = {}
        for row_index, row in enumerate(rows):
            if not isinstance(row, Mapping):
                issues.append({
                    "code": "INVALID_ROW",
                    "source_id": source_id,
                    "row_index": row_index,
                })
                continue
            raw_timestamp = row.get("timestamp")
            if not isinstance(raw_timestamp, str):
                issues.append({
                    "code": "INVALID_TIMESTAMP",
                    "source_id": source_id,
                    "row_index": row_index,
                })
                continue
            try:
                timestamp = datetime.fromisoformat(
                    raw_timestamp.replace("Z", "+00:00")
                )
            except ValueError:
                issues.append({
                    "code": "INVALID_TIMESTAMP",
                    "source_id": source_id,
                    "row_index": row_index,
                })
                continue
            if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                issues.append({
                    "code": "NAIVE_TIMESTAMP",
                    "source_id": source_id,
                    "row_index": row_index,
                })
                continue
            timestamp = timestamp.astimezone(UTC)
            if timestamp in indexed:
                issues.append({
                    "code": "DUPLICATE_TIMESTAMP",
                    "source_id": source_id,
                    "timestamp": timestamp.isoformat(),
                    "row_index": row_index,
                })
                continue
            values: dict[str, float] = {}
            for field in _FIELDS:
                value = row.get(field)
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    issues.append({
                        "code": "INVALID_VALUE",
                        "source_id": source_id,
                        "timestamp": timestamp.isoformat(),
                        "field": field,
                    })
                    continue
                if not math.isfinite(value):
                    issues.append({
                        "code": "NON_FINITE_VALUE",
                        "source_id": source_id,
                        "timestamp": timestamp.isoformat(),
                        "field": field,
                    })
                    continue
                values[field] = float(value)
            indexed[timestamp] = values
        normalized[source_id] = indexed

    source_ids.sort()
    all_timestamps = sorted({
        timestamp
        for indexed in normalized.values()
        for timestamp in indexed
    })
    missing_records: list[dict[str, Any]] = []
    conflicts: list[dict[str, Any]] = []
    for timestamp in all_timestamps:
        present = [
            source_id
            for source_id in source_ids
            if timestamp in normalized[source_id]
        ]
        missing = [source_id for source_id in source_ids if source_id not in present]
        if missing:
            missing_records.append({
                "timestamp": timestamp.isoformat(),
                "present_sources": present,
                "missing_sources": missing,
            })
        for field in _FIELDS:
            field_values = {
                source_id: normalized[source_id][timestamp][field]
                for source_id in present
                if field in normalized[source_id][timestamp]
            }
            if len(field_values) < 2:
                continue
            values = list(field_values.values())
            if max(values) - min(values) > absolute_tolerance:
                conflicts.append({
                    "timestamp": timestamp.isoformat(),
                    "field": field,
                    "source_values": field_values,
                    "spread": max(values) - min(values),
                })

    if conflicts or missing_records or issues:
        status = "review_required"
    else:
        status = "matched"

    summary = {
        "source_ids": sorted(source_ids),
        "timestamps_compared": len(all_timestamps),
        "missing_record_count": len(missing_records),
        "conflict_count": len(conflicts),
        "issue_count": len(issues),
        "absolute_tolerance": float(absolute_tolerance),
        "status": status,
    }
    canonical_result = {
        **summary,
        "missing_records": missing_records,
        "conflicts": conflicts,
        "issues": issues,
        "normalized_source_values": {
            source_id: {
                timestamp.isoformat(): normalized[source_id][timestamp]
                for timestamp in sorted(normalized[source_id])
            }
            for source_id in sorted(normalized)
        },
    }
    reconciliation_id = hashlib.sha256(
        json.dumps(
            canonical_result, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()
    return {
        "reconciliation_id": reconciliation_id,
        **summary,
        "missing_records": missing_records,
        "conflicts": conflicts,
        "issues": issues,
        "canonical_source_selected": None,
        "values_averaged_or_replaced": False,
        "research_only": True,
    }
