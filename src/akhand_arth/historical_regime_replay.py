"""Point-in-time replay verification for persisted historical regime maps."""
from __future__ import annotations

import hashlib
import json
from typing import Any

from akhand_arth.historical_regime_mapping import build_historical_regime_map
from akhand_arth.historical_regime_store import HistoricalRegimeStore


def verify_historical_regime_replay(
    bars: list[dict[str, Any]],
    *,
    mapping_id: str,
    store: HistoricalRegimeStore,
) -> dict[str, Any]:
    """Rebuild a stored mapping from its provenance/config and compare exactly.

    This verifies deterministic reproducibility against the caller-supplied bars.
    It does not authenticate those bars or prove that the source digest is genuine.
    """
    if not isinstance(store, HistoricalRegimeStore):
        raise TypeError("store must be a HistoricalRegimeStore")
    if not isinstance(mapping_id, str) or len(mapping_id) != 64:
        raise ValueError("mapping_id must be a 64-character SHA-256")

    stored = store.load(mapping_id)
    if stored is None:
        return {
            "mapping_id": mapping_id,
            "status": "missing",
            "matched": False,
            "reason": "mapping_not_found",
            "research_only": True,
        }

    config = stored.get("config")
    if not isinstance(config, dict):
        raise ValueError("stored mapping config must be a dictionary")
    required_config = (
        "lookback",
        "min_observations",
        "confirmations",
        "trend_threshold",
        "high_volatility_threshold",
        "low_volatility_threshold",
    )
    if any(key not in config for key in required_config):
        raise ValueError("stored mapping config is incomplete")

    rebuilt = build_historical_regime_map(
        bars,
        instrument_id=stored["instrument_id"],
        timeframe=stored["timeframe"],
        session_id=stored["session_id"],
        source_data_sha256=stored["source_data_sha256"],
        **{key: config[key] for key in required_config},
    )
    matched = rebuilt == stored
    replay_payload = {
        "stored_mapping_id": mapping_id,
        "rebuilt_mapping_id": rebuilt["mapping_id"],
        "matched": matched,
    }
    replay_id = hashlib.sha256(
        json.dumps(replay_payload, sort_keys=True, separators=(",", ":")).encode(
            "utf-8"
        )
    ).hexdigest()
    return {
        "replay_id": replay_id,
        "mapping_id": mapping_id,
        "rebuilt_mapping_id": rebuilt["mapping_id"],
        "status": "verified" if matched else "mismatch",
        "matched": matched,
        "reason": "exact_match" if matched else "recomputed_artifact_differs",
        "snapshot_count": rebuilt["snapshot_count"],
        "transition_count": rebuilt["transition_count"],
        "research_only": True,
    }
