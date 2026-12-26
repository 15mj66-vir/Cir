"""Verify reproducibility of a previously certified historical dataset."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from typing import Any

from akhand_arth.historical_data_certification import certify_historical_dataset


def verify_historical_data_certification_replay(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    expected_certification_id: str,
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Re-run the certification gates and compare with a stored certification ID.

    This is a deterministic certification replay over caller-supplied inputs.
    It does not restore bytes from archival storage or prove that parsed bars
    originated from the artifact bytes in a source manifest.
    """
    if not isinstance(expected_certification_id, str) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", expected_certification_id
    ):
        raise ValueError("expected_certification_id must be a 64-character SHA-256")

    current = certify_historical_dataset(
        sources, absolute_tolerance=absolute_tolerance
    )
    current_id = current["certification_id"]
    is_certified = current["status"] == "certified_for_research"
    matched = is_certified and current_id == expected_certification_id.lower()
    if not is_certified:
        status = "blocked"
        reason = "current_certification_blocked"
    elif matched:
        status = "verified"
        reason = "exact_certification_match"
    else:
        status = "mismatch"
        reason = "certification_id_changed"

    replay_payload = {
        "expected_certification_id": expected_certification_id.lower(),
        "actual_certification_id": current_id,
        "status": status,
        "reason": reason,
    }
    replay_id = hashlib.sha256(
        json.dumps(
            replay_payload, sort_keys=True, separators=(",", ":")
        ).encode("utf-8")
    ).hexdigest()
    return {
        "replay_id": replay_id,
        "expected_certification_id": expected_certification_id.lower(),
        "actual_certification_id": current_id,
        "status": status,
        "matched": matched,
        "reason": reason,
        "current_certification": current,
        "research_only": True,
        "live_trading_enabled": False,
    }
