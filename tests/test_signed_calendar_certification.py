from __future__ import annotations

import base64
import hashlib
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from akhand_arth.calendar_signature_verification import canonical_calendar_bytes
from akhand_arth.historical_data_certification import (
    certify_historical_artifacts_with_signed_calendars,
)


def _signed_source(private_key: Ed25519PrivateKey) -> dict[str, Any]:
    artifact = (
        b"timestamp,session_id,is_complete,open,high,low,close,volume\n"
        b"2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\n"
    )
    manifest = {
        "provider": "fixture",
        "instrument_id": "TEST",
        "timeframe": "1m",
        "session_id": "S1",
        "schema_version": "1",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "record_count": 1,
        "byte_size": len(artifact),
        "sha256": hashlib.sha256(artifact).hexdigest(),
    }
    calendar = {
        "calendar_id": "TEST-EQ-2026",
        "schema_version": "1",
        "provider": "Test Exchange",
        "publication_id": "PUB-001",
        "exchange": "TEST",
        "segment": "EQ",
        "timezone": "Asia/Kolkata",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "effective_from": "2026-01-01",
        "effective_to": "2026-01-31",
        "holidays": [],
        "sessions": [{
            "session_id": "S1",
            "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00+05:30",
            "close": "2026-01-05T15:30:00+05:30",
            "breaks": [],
        }],
    }
    signature = base64.b64encode(
        private_key.sign(canonical_calendar_bytes(calendar))
    ).decode("ascii")
    return {
        "artifact": artifact,
        "manifest": manifest,
        "calendar": calendar,
        "calendar_signature": signature,
        "calendar_key_id": "test-key",
        "expected_publisher": "Test Exchange",
        "bar_interval_seconds": 60,
        "expected_interval_seconds": 60,
    }


def _trusted_keys(private_key: Ed25519PrivateKey) -> dict[str, dict[str, Any]]:
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "test-key": {
            "algorithm": "Ed25519",
            "public_key_b64": base64.b64encode(public_key).decode("ascii"),
            "publisher": "Test Exchange",
            "valid_from": "2025-01-01T00:00:00+00:00",
            "valid_to": "2027-01-01T00:00:00+00:00",
            "revoked": False,
            "trust_status": "pinned",
        }
    }


def test_signed_calendar_artifacts_can_be_certified_for_research() -> None:
    private_key = Ed25519PrivateKey.generate()
    result = certify_historical_artifacts_with_signed_calendars(
        {
            "source_a": _signed_source(private_key),
            "source_b": _signed_source(private_key),
        },
        trusted_keys=_trusted_keys(private_key),
    )
    assert result["status"] == "certified_for_research"
    assert result["authority_authenticated"] is True
    assert result["trust_basis"] == "operator_pinned_ed25519_key_registry"
    assert result["live_trading_enabled"] is False


def test_invalid_calendar_signature_blocks_certification() -> None:
    private_key = Ed25519PrivateKey.generate()
    first = _signed_source(private_key)
    second = _signed_source(private_key)
    second["calendar"]["publication_id"] = "tampered"
    result = certify_historical_artifacts_with_signed_calendars(
        {"source_a": first, "source_b": second},
        trusted_keys=_trusted_keys(private_key),
    )
    assert result["status"] == "blocked"
    assert result["certification"] is None
    assert result["authority_authenticated"] is False
    assert "source_b" in result["signature_issues"]
