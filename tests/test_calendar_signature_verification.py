from __future__ import annotations

import base64
from typing import Any

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from akhand_arth.calendar_signature_verification import (
    canonical_calendar_bytes,
    verify_calendar_ed25519_signature,
)


def _signed_fixture() -> tuple[dict[str, Any], str, dict[str, dict[str, Any]]]:
    private_key = Ed25519PrivateKey.generate()
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    calendar: dict[str, Any] = {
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
        "sessions": [],
    }
    signature = base64.b64encode(
        private_key.sign(canonical_calendar_bytes(calendar))
    ).decode("ascii")
    keys = {
        "test-key-1": {
            "algorithm": "Ed25519",
            "public_key_b64": base64.b64encode(public_key).decode("ascii"),
            "publisher": "Test Exchange",
            "valid_from": "2025-01-01T00:00:00+00:00",
            "valid_to": "2027-01-01T00:00:00+00:00",
            "revoked": False,
            "trust_status": "pinned",
        }
    }
    return calendar, signature, keys


def test_valid_pinned_ed25519_signature_is_verified() -> None:
    calendar, signature, keys = _signed_fixture()
    result = verify_calendar_ed25519_signature(
        calendar,
        signature_b64=signature,
        key_id="test-key-1",
        trusted_keys=keys,
        expected_publisher="Test Exchange",
    )
    assert result["status"] == "verified"
    assert result["signature_verified"] is True
    assert result["trust_registry_authenticated"] is False
    assert result["live_trading_enabled"] is False


def test_tampered_calendar_fails_signature_verification() -> None:
    calendar, signature, keys = _signed_fixture()
    calendar["publication_id"] = "TAMPERED"
    with pytest.raises(ValueError, match="signature verification failed"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_unknown_key_is_rejected() -> None:
    calendar, signature, keys = _signed_fixture()
    with pytest.raises(ValueError, match="not present"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="unknown",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_revoked_or_unpinned_key_is_rejected() -> None:
    calendar, signature, keys = _signed_fixture()
    keys["test-key-1"]["revoked"] = True
    with pytest.raises(ValueError, match="revoked"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_wrong_publisher_is_rejected() -> None:
    calendar, signature, keys = _signed_fixture()
    with pytest.raises(ValueError, match="publisher"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Different Exchange",
        )


def test_key_validity_window_is_enforced() -> None:
    calendar, signature, keys = _signed_fixture()
    keys["test-key-1"]["valid_to"] = "2025-12-31T00:00:00+00:00"
    with pytest.raises(ValueError, match="validity"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_invalid_signature_encoding_is_rejected() -> None:
    calendar, _, keys = _signed_fixture()
    with pytest.raises(ValueError, match="base64"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64="not-base64!",
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_canonical_bytes_ignore_detached_signature_metadata() -> None:
    calendar, _, _ = _signed_fixture()
    first = canonical_calendar_bytes(calendar)
    decorated = {\n        **calendar, "signature": "ignored",\n        "signature_b64": "ignored", "key_id": "ignored",\n    }
    assert canonical_calendar_bytes(decorated) == first


@pytest.mark.parametrize(
    "key_change, message",
    [
        (lambda entry: entry.update({"algorithm": "RSA"}), "algorithm"),
        (lambda entry: entry.update({"trust_status": "unverified"}), "not operator-pinned"),
        (lambda entry: entry.update({"revoked": None}), "revoked or revocation"),
        (lambda entry: entry.update({"valid_to": "invalid"}), "timezone-aware ISO-8601"),
        (\n            lambda entry: entry.update({"valid_from": "2025-01-01T00:00:00"}),\n            "timezone-aware ISO-8601",\n        ),
        (\n            lambda entry: entry.update({"valid_from": "2027-01-01T00:00:00+00:00"}),\n            "validity window",\n        ),
        (lambda entry: entry.update({"public_key_b64": "bad"}), "base64"),
        (\n            lambda entry: entry.update({"public_key_b64": base64.b64encode(b"short").decode()}),\n            "exactly 32 bytes",\n        ),
    ],
)
def test_untrusted_or_malformed_key_entries_fail_closed(key_change, message: str) -> None:
    calendar, signature, keys = _signed_fixture()
    key_change(keys["test-key-1"])
    with pytest.raises(ValueError, match=message):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=signature,
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_signature_wrong_length_is_rejected() -> None:
    calendar, _, keys = _signed_fixture()
    with pytest.raises(ValueError, match="exactly 64 bytes"):
        verify_calendar_ed25519_signature(
            calendar,
            signature_b64=base64.b64encode(b"short").decode(),
            key_id="test-key-1",
            trusted_keys=keys,
            expected_publisher="Test Exchange",
        )


def test_non_json_calendar_payload_is_rejected() -> None:
    calendar, _, _ = _signed_fixture()
    calendar["not_json"] = object()
    with pytest.raises(ValueError, match="JSON-serializable"):
        canonical_calendar_bytes(calendar)


def test_invalid_call_arguments_are_rejected() -> None:
    calendar, signature, keys = _signed_fixture()
    with pytest.raises(ValueError, match="calendar must be a mapping"):
        canonical_calendar_bytes(None)
    with pytest.raises(ValueError, match="key_id"):
        verify_calendar_ed25519_signature(
            calendar, signature_b64=signature, key_id=" ",
            trusted_keys=keys, expected_publisher="Test Exchange",
        )
    with pytest.raises(ValueError, match="expected_publisher"):
        verify_calendar_ed25519_signature(
            calendar, signature_b64=signature, key_id="test-key-1",
            trusted_keys=keys, expected_publisher=" ",
        )
    with pytest.raises(ValueError, match="trusted_keys"):
        verify_calendar_ed25519_signature(
            calendar, signature_b64=signature, key_id="test-key-1",
            trusted_keys=None, expected_publisher="Test Exchange",
        )
