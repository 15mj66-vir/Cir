"""Verify historical data artifact hashes against explicit source manifests."""
from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Mapping
from datetime import datetime
from typing import Any


_REQUIRED_TEXT = (
    "provider",
    "instrument_id",
    "timeframe",
    "session_id",
    "schema_version",
)


def verify_historical_source_manifest(
    artifact: bytes,
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Verify byte-level integrity and required provenance metadata.

    A matching SHA-256 proves only that these bytes match the digest in the
    supplied manifest. It does not authenticate the provider or manifest.
    """
    if not isinstance(artifact, bytes):
        raise ValueError("artifact must be bytes")
    if not isinstance(manifest, Mapping):
        raise ValueError("manifest must be a mapping")

    for field in _REQUIRED_TEXT:
        value = manifest.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"manifest {field} must be a non-empty string")

    expected_hash = manifest.get("sha256")
    if not isinstance(expected_hash, str) or not re.fullmatch(
        r"[0-9a-fA-F]{64}", expected_hash
    ):
        raise ValueError("manifest sha256 must be a 64-character hexadecimal digest")

    expected_size = manifest.get("byte_size")
    if (
        isinstance(expected_size, bool)
        or not isinstance(expected_size, int)
        or expected_size < 0
    ):
        raise ValueError("manifest byte_size must be a non-negative integer")

    record_count = manifest.get("record_count")
    if (
        isinstance(record_count, bool)
        or not isinstance(record_count, int)
        or record_count < 0
    ):
        raise ValueError("manifest record_count must be a non-negative integer")

    retrieved_at = manifest.get("retrieved_at")
    if not isinstance(retrieved_at, str):
        raise ValueError("manifest retrieved_at must be timezone-aware ISO-8601 text")
    try:
        parsed_time = datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("manifest retrieved_at must be valid ISO-8601") from exc
    if parsed_time.tzinfo is None or parsed_time.utcoffset() is None:
        raise ValueError("manifest retrieved_at must include a timezone")

    actual_hash = hashlib.sha256(artifact).hexdigest()
    actual_size = len(artifact)
    hash_matches = actual_hash == expected_hash.lower()
    size_matches = actual_size == expected_size

    identity = {
        "provider": manifest["provider"],
        "instrument_id": manifest["instrument_id"],
        "timeframe": manifest["timeframe"],
        "session_id": manifest["session_id"],
        "schema_version": manifest["schema_version"],
        "retrieved_at": retrieved_at,
        "record_count": record_count,
        "byte_size": expected_size,
        "sha256": expected_hash.lower(),
    }
    provenance_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()

    return {
        "status": "verified" if hash_matches and size_matches else "mismatch",
        "is_valid": hash_matches and size_matches,
        "provenance_id": provenance_id,
        "expected_sha256": expected_hash.lower(),
        "actual_sha256": actual_hash,
        "expected_byte_size": expected_size,
        "actual_byte_size": actual_size,
        "hash_matches": hash_matches,
        "size_matches": size_matches,
        "provider_authenticated": False,
        "verification_scope": "artifact_byte_integrity_and_manifest_shape",
        "research_only": True,
    }
