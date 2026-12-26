from __future__ import annotations

import hashlib

import pytest

from akhand_arth.historical_source_provenance import (
    verify_historical_source_manifest,
)


def make_manifest(artifact: bytes) -> dict[str, object]:
    return {
        "provider": "synthetic-fixture",
        "instrument_id": "NSE:TEST",
        "timeframe": "1d",
        "session_id": "NSE-2026-01-05",
        "schema_version": "1",
        "retrieved_at": "2026-01-06T08:00:00+05:30",
        "record_count": 2,
        "byte_size": len(artifact),
        "sha256": hashlib.sha256(artifact).hexdigest(),
    }


def test_matching_artifact_and_manifest_verify() -> None:
    artifact = b"date,open,high,low,close\n2026-01-05,10,12,9,11\n"
    result = verify_historical_source_manifest(artifact, make_manifest(artifact))
    assert result["status"] == "verified"
    assert result["is_valid"] is True
    assert result["provider_authenticated"] is False
    assert result["provenance_id"]


def test_changed_bytes_fail_hash_verification() -> None:
    artifact = b"original historical data"
    result = verify_historical_source_manifest(
        b"modified historical data", make_manifest(artifact)
    )
    assert result["status"] == "mismatch"
    assert result["hash_matches"] is False


def test_wrong_byte_size_fails_verification() -> None:
    artifact = b"historical data"
    manifest = make_manifest(artifact)
    manifest["byte_size"] = len(artifact) + 1
    result = verify_historical_source_manifest(artifact, manifest)
    assert result["is_valid"] is False
    assert result["size_matches"] is False


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("provider", ""),
        ("sha256", "not-a-hash"),
        ("byte_size", -1),
        ("record_count", -1),
        ("retrieved_at", "2026-01-06T08:00:00"),
    ],
)
def test_invalid_manifest_fields_are_rejected(
    field: str, value: object
) -> None:
    artifact = b"fixture"
    manifest = make_manifest(artifact)
    manifest[field] = value
    with pytest.raises(ValueError):
        verify_historical_source_manifest(artifact, manifest)
