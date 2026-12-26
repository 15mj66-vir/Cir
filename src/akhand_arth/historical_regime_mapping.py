"""Reproducible historical market-regime mapping over validated completed bars."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any

from akhand_arth.completed_bar_features import completed_bar_regime_features
from akhand_arth.market_regime import classify_market_regime
from akhand_arth.regime_transitions import confirmed_regime_transitions


def build_historical_regime_map(
    bars: Sequence[Mapping[str, Any]],
    *,
    instrument_id: str,
    timeframe: str,
    session_id: str,
    source_data_sha256: str,
    lookback: int = 20,
    min_observations: int = 20,
    confirmations: int = 2,
    trend_threshold: float = 0.25,
    high_volatility_threshold: float = 0.03,
    low_volatility_threshold: float = 0.01,
) -> dict[str, Any]:
    """Build a deterministic, point-in-time map from completed OHLC bars.

    Each input bar must contain an ISO-8601 timezone-aware timestamp,
    is_complete=True, and valid high/low/close values. Bars must be strictly
    chronological. The caller remains responsible for independently validating
    source data, exchange sessions, corporate actions, and the supplied SHA-256.

    Snapshots begin only when lookback + 1 bars are available. Every feature
    window ends at the snapshot bar, so no later bar is read. The returned map
    is an in-memory research artifact; this function does not persist data.
    """
    for name, value in (
        ("instrument_id", instrument_id),
        ("timeframe", timeframe),
        ("session_id", session_id),
    ):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"{name} must be a non-empty string")
    if not isinstance(source_data_sha256, str) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", source_data_sha256
    ):
        raise ValueError("source_data_sha256 must be a 64-character hexadecimal SHA-256")
    if isinstance(bars, (str, bytes)) or not isinstance(bars, Sequence):
        raise ValueError("bars must be a sequence of completed OHLC mappings")
    if len(bars) < lookback + 1:
        raise ValueError("not enough bars to produce a historical regime snapshot")
    if min_observations > lookback:
        raise ValueError("min_observations cannot exceed lookback")

    timestamps: list[str] = []
    previous: datetime | None = None
    for index, bar in enumerate(bars):
        if not isinstance(bar, Mapping):
            raise ValueError(f"bar {index} must be a mapping")
        if bar.get("is_complete") is not True:
            raise ValueError(f"bar {index} must be explicitly marked is_complete=True")
        raw_timestamp = bar.get("timestamp")
        if not isinstance(raw_timestamp, str):
            raise ValueError(f"bar {index} timestamp must be an ISO-8601 string")
        try:
            timestamp = datetime.fromisoformat(raw_timestamp.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"bar {index} timestamp is invalid") from exc
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError(f"bar {index} timestamp must include a timezone")
        if previous is not None and timestamp <= previous:
            raise ValueError("bar timestamps must be strictly increasing")
        previous = timestamp
        timestamps.append(timestamp.isoformat())

    snapshots: list[dict[str, Any]] = []
    for end_index in range(lookback, len(bars)):
        window = bars[end_index - lookback : end_index + 1]
        features = completed_bar_regime_features(window, lookback=lookback)
        regime = classify_market_regime(
            directional_bias=features["directional_bias"],
            trend_strength=features["trend_strength"],
            realized_volatility=features["realized_volatility"],
            observations=int(features["observations"]),
            min_observations=min_observations,
            trend_threshold=trend_threshold,
            high_volatility_threshold=high_volatility_threshold,
            low_volatility_threshold=low_volatility_threshold,
        )
        snapshots.append(
            {
                "timestamp": timestamps[end_index],
                "instrument_id": instrument_id,
                "timeframe": timeframe,
                "session_id": session_id,
                "source_data_sha256": source_data_sha256.lower(),
                "features": features,
                "trend_state": regime["trend_state"],
                "volatility_state": regime["volatility_state"],
                "is_classified": regime["is_classified"],
            }
        )

    transition_inputs = [
        {
            "timestamp": item["timestamp"],
            "trend_state": item["trend_state"],
            "volatility_state": item["volatility_state"],
        }
        for item in snapshots
    ]
    transitions = confirmed_regime_transitions(
        transition_inputs, confirmations=confirmations
    )
    config = {
        "lookback": lookback,
        "min_observations": min_observations,
        "confirmations": confirmations,
        "trend_threshold": trend_threshold,
        "high_volatility_threshold": high_volatility_threshold,
        "low_volatility_threshold": low_volatility_threshold,
        "feature_algorithm": "completed_bar_regime_features_v1",
        "classifier_algorithm": "two_axis_market_regime_v1",
        "transition_algorithm": "confirmed_regime_transitions_v1",
    }
    identity_payload = {
        "instrument_id": instrument_id,
        "timeframe": timeframe,
        "session_id": session_id,
        "source_data_sha256": source_data_sha256.lower(),
        "config": config,
        "snapshots": snapshots,
        "transitions": transitions,
    }
    canonical = json.dumps(identity_payload, sort_keys=True, separators=(",", ":"))
    mapping_id = hashlib.sha256(canonical.encode("utf-8")).hexdigest()

    return {
        "mapping_id": mapping_id,
        "instrument_id": instrument_id,
        "timeframe": timeframe,
        "session_id": session_id,
        "source_data_sha256": source_data_sha256.lower(),
        "config": config,
        "snapshot_count": len(snapshots),
        "classified_snapshot_count": sum(item["is_classified"] for item in snapshots),
        "transition_count": len(transitions),
        "snapshots": snapshots,
        "transitions": transitions,
        "persistence_status": "not_persisted",
        "research_only": True,
    }
