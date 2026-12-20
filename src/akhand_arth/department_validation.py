"""Revision-bound Ed25519 validation evidence for department readiness.

Only a trusted CI issuer holds the private signing key. Runtime services load
public verification keys only, so a compromised verifier cannot forge evidence.
"""
from __future__ import annotations

import base64
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

_SHA = re.compile(r"^[0-9a-f]{40}$")
_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")
_MAX_EVIDENCE_AGE = timedelta(hours=24)
_MAX_EVIDENCE_LIFETIME = timedelta(hours=24)

# A certificate is meaningful only for the exact suite authorized for its department.
# Add a department here only after its implementation and dedicated CI suite exist.
DEPARTMENT_VALIDATION_SUITES = {
    "core-research": frozenset({"python-ci-3.11-3.13-crewai"}),
}
_ALLOWED_FIELDS = {
    "department_id", "implementation_revision", "test_suite_id",
    "result", "issued_at", "expires_at", "key_id",
}


def _canonical(value: dict[str, Any]) -> bytes:
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def _timestamp(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise ValueError(f"{field} must be an ISO-8601 timestamp")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{field} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise ValueError(f"{field} must be timezone-aware")
    return parsed.astimezone(UTC)


def sign_validation_evidence(
    claims: dict[str, Any], *, private_key: bytes
) -> dict[str, Any]:
    """Trusted-issuer helper; private key must remain in CI secret storage."""
    if len(private_key) != 32:
        raise ValueError("Ed25519 private key must be exactly 32 raw bytes")
    if set(claims) != _ALLOWED_FIELDS:
        raise ValueError("validation evidence claims have an invalid field set")
    signer = Ed25519PrivateKey.from_private_bytes(private_key)
    signature = signer.sign(_canonical(claims))
    return {
        **claims,
        "signature": base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii"),
    }


def public_key_hex_from_private(private_key: bytes) -> str:
    """Issuer-side helper for provisioning the public key to runtime config."""
    if len(private_key) != 32:
        raise ValueError("Ed25519 private key must be exactly 32 raw bytes")
    public_key = Ed25519PrivateKey.from_private_bytes(private_key).public_key()
    raw = public_key.public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return raw.hex()


@dataclass(frozen=True, slots=True)
class VerifiedDepartmentValidation:
    department_id: str
    implementation_revision: str
    test_suite_id: str
    issued_at: datetime
    expires_at: datetime
    key_id: str


class DepartmentValidationEvidenceVerifier:
    """Verify signed test results using public keys only."""

    def __init__(
        self,
        public_keys: dict[str, bytes],
        *,
        expected_revision: str,
        now: datetime,
    ) -> None:
        if not _SHA.fullmatch(expected_revision):
            raise ValueError("expected revision must be a full 40-character commit SHA")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("verification clock must be timezone-aware")
        if not public_keys or any(
            not key_id or len(key) != 32 for key_id, key in public_keys.items()
        ):
            raise ValueError("Ed25519 public keys need non-empty IDs and exactly 32 bytes")
        self._keys = {
            key_id: Ed25519PublicKey.from_public_bytes(key)
            for key_id, key in public_keys.items()
        }
        self._revision = expected_revision
        self._now = now.astimezone(UTC)

    def verify(self, record: object) -> VerifiedDepartmentValidation:
        if not isinstance(record, dict):
            raise ValueError("validation evidence record must be an object")
        if set(record) != _ALLOWED_FIELDS | {"signature"}:
            raise ValueError("validation evidence fields are invalid")
        claims = {key: record[key] for key in _ALLOWED_FIELDS}
        key_id = claims["key_id"]
        signature_text = record["signature"]
        if not isinstance(key_id, str) or key_id not in self._keys:
            raise ValueError("validation evidence key is unknown")
        if not isinstance(signature_text, str) or not _B64URL.fullmatch(signature_text):
            raise ValueError("validation evidence signature encoding is invalid")
        try:
            signature = base64.urlsafe_b64decode(
                signature_text + "=" * (-len(signature_text) % 4)
            )
            self._keys[key_id].verify(signature, _canonical(claims))
        except (ValueError, InvalidSignature) as exc:
            raise ValueError("validation evidence signature mismatch") from exc

        department_id = claims["department_id"]
        revision = claims["implementation_revision"]
        suite = claims["test_suite_id"]
        if not isinstance(department_id, str) or not department_id.strip():
            raise ValueError("validation evidence department is invalid")
        if revision != self._revision or not isinstance(revision, str):
            raise ValueError("validation evidence revision does not match runtime")
        allowed_suites = DEPARTMENT_VALIDATION_SUITES.get(department_id, frozenset())
        if not isinstance(suite, str) or suite not in allowed_suites:
            raise ValueError(
                "validation evidence test suite is not authorized for this department"
            )
        if claims["result"] != "passed":
            raise ValueError("validation evidence result is not passed")

        issued = _timestamp(claims["issued_at"], "issued_at")
        expires = _timestamp(claims["expires_at"], "expires_at")
        if issued > self._now or expires <= self._now:
            raise ValueError("validation evidence is not currently valid")
        if expires <= issued or expires - issued > _MAX_EVIDENCE_LIFETIME:
            raise ValueError("validation evidence lifetime is invalid")
        if self._now - issued > _MAX_EVIDENCE_AGE:
            raise ValueError("validation evidence is stale")
        return VerifiedDepartmentValidation(
            department_id, revision, suite, issued, expires, key_id
        )


def load_verified_department_results(
    evidence_path: str | Path | None,
    *,
    key_id: str | None,
    public_key_hex: str | None,
    expected_revision: str | None,
    now: datetime,
    allowed_departments: set[str],
) -> dict[str, VerifiedDepartmentValidation]:
    """Load runtime evidence; absent or invalid configuration returns no passes."""
    if not evidence_path or not key_id or not public_key_hex or not expected_revision:
        return {}
    try:
        public_key = bytes.fromhex(public_key_hex)
        verifier = DepartmentValidationEvidenceVerifier(
            {key_id: public_key}, expected_revision=expected_revision, now=now
        )
        raw = json.loads(Path(evidence_path).read_text("utf-8"))
        if not isinstance(raw, list):
            return {}
        verified: dict[str, VerifiedDepartmentValidation] = {}
        for record in raw:
            item = verifier.verify(record)
            if item.department_id not in allowed_departments:
                return {}
            if item.department_id in verified:
                return {}
            verified[item.department_id] = item
        return verified
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {}
