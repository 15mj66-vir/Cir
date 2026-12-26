"""Verify Ed25519 signatures on canonical exchange calendar manifests."""
from __future__ import annotations

import base64
import hashlib
import json
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey


def canonical_calendar_bytes(calendar: Mapping[str, Any]) -> bytes:
    """Serialize calendar data deterministically, excluding detached signature fields."""
    if not isinstance(calendar, Mapping):
        raise ValueError("calendar must be a mapping")
    payload = {
        key: value
        for key, value in calendar.items()
        if key not in {"signature", "signature_b64", "key_id"}
    }
    try:
        return json.dumps(
            payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    except (TypeError, ValueError) as exc:
        raise ValueError("calendar must contain JSON-serializable values") from exc


def verify_calendar_ed25519_signature(
    calendar: Mapping[str, Any],
    *,
    signature_b64: str,
    key_id: str,
    trusted_keys: Mapping[str, Mapping[str, Any]],
    expected_publisher: str,
) -> dict[str, Any]:
    """Verify detached Ed25519 signature against an operator-pinned key registry.

    A key entry requires algorithm, public_key_b64, publisher, valid_from,
    valid_to, revoked and trust_status='pinned'. The caller owns the trust
    registry; this function does not fetch or authenticate it.
    """
    if not isinstance(key_id, str) or not key_id.strip():
        raise ValueError("key_id must be a non-empty string")
    if not isinstance(expected_publisher, str) or not expected_publisher.strip():
        raise ValueError("expected_publisher must be a non-empty string")
    if not isinstance(trusted_keys, Mapping):
        raise ValueError("trusted_keys must be a mapping")
    entry = trusted_keys.get(key_id)
    if not isinstance(entry, Mapping):
        raise ValueError("signing key is not present in the trusted key registry")
    if entry.get("algorithm") != "Ed25519":
        raise ValueError("trusted key algorithm must be Ed25519")
    if entry.get("trust_status") != "pinned":
        raise ValueError("signing key is not operator-pinned")
    if entry.get("revoked") is not False:
        raise ValueError("signing key is revoked or revocation status is unknown")
    publisher = entry.get("publisher")
    if publisher != expected_publisher:
        raise ValueError("signing key publisher does not match expected publisher")

    def parse_time(value: Any, label: str) -> datetime:
        if not isinstance(value, str):
            raise ValueError(f"{label} must be timezone-aware ISO-8601")
        try:
            parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        except ValueError as exc:
            raise ValueError(f"{label} must be timezone-aware ISO-8601") from exc
        if parsed.tzinfo is None or parsed.utcoffset() is None:
            raise ValueError(f"{label} must be timezone-aware ISO-8601")
        return parsed

    retrieved = parse_time(calendar.get("retrieved_at"), "calendar retrieved_at")
    valid_from = parse_time(entry.get("valid_from"), "key valid_from")
    valid_to = parse_time(entry.get("valid_to"), "key valid_to")
    if valid_to <= valid_from:
        raise ValueError("key validity window is invalid")
    if not valid_from <= retrieved <= valid_to:
        raise ValueError("calendar retrieval time falls outside signing key validity")

    try:
        public_bytes = base64.b64decode(entry["public_key_b64"], validate=True)
        signature = base64.b64decode(signature_b64, validate=True)
    except (KeyError, TypeError, ValueError) as exc:
        raise ValueError("public key or signature is not valid base64") from exc
    if len(public_bytes) != 32:
        raise ValueError("Ed25519 public key must be exactly 32 bytes")
    if len(signature) != 64:
        raise ValueError("Ed25519 signature must be exactly 64 bytes")

    payload = canonical_calendar_bytes(calendar)
    try:
        Ed25519PublicKey.from_public_bytes(public_bytes).verify(signature, payload)
    except (InvalidSignature, ValueError) as exc:
        raise ValueError("calendar Ed25519 signature verification failed") from exc

    return {
        "status": "verified",
        "signature_verified": True,
        "key_id": key_id,
        "publisher": publisher,
        "algorithm": "Ed25519",
        "signed_payload_sha256": hashlib.sha256(payload).hexdigest(),
        "trust_basis": "operator_pinned_key_registry",
        "trust_registry_authenticated": False,
        "research_only": True,
        "live_trading_enabled": False,
    }
