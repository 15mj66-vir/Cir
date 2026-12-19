"""Revision-bound signed validation evidence for department readiness.

Evidence is issued by a trusted CI/validation process and verified read-only by
runtime services. HMAC is transitional: issuer and verifier share the same
secret, so a compromised verifier can also forge evidence. Never distribute
this key to browsers or untrusted workloads.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

_SHA = re.compile(r"^[0-9a-f]{40}$")
_B64URL = re.compile(r"^[A-Za-z0-9_-]+$")
_MAX_EVIDENCE_AGE = timedelta(hours=24)
_MAX_EVIDENCE_LIFETIME = timedelta(hours=24)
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
    claims: dict[str, Any], *, key: bytes
) -> dict[str, Any]:
    """Trusted-issuer helper. Keep the key in CI secret storage only."""
    if len(key) < 32:
        raise ValueError("validation signing key must contain at least 32 bytes")
    if set(claims) != _ALLOWED_FIELDS:
        raise ValueError("validation evidence claims have an invalid field set")
    signature = hmac.new(key, _canonical(claims), hashlib.sha256).digest()
    return {
        **claims,
        "signature": base64.urlsafe_b64encode(signature).rstrip(b"=").decode("ascii"),
    }


@dataclass(frozen=True, slots=True)
class VerifiedDepartmentValidation:
    department_id: str
    implementation_revision: str
    test_suite_id: str
    issued_at: datetime
    expires_at: datetime
    key_id: str


class DepartmentValidationEvidenceVerifier:
    """Verify signed test results bound to an exact source revision."""

    def __init__(
        self,
        keys: dict[str, bytes],
        *,
        expected_revision: str,
        now: datetime,
    ) -> None:
        if not _SHA.fullmatch(expected_revision):
            raise ValueError("expected revision must be a full 40-character commit SHA")
        if now.tzinfo is None or now.utcoffset() is None:
            raise ValueError("verification clock must be timezone-aware")
        if not keys or any(not key_id or len(key) < 32 for key_id, key in keys.items()):
            raise ValueError("validation keys need non-empty IDs and at least 32 bytes")
        self._keys = dict(keys)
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
        except Exception as exc:
            raise ValueError("validation evidence signature encoding is invalid") from exc
        expected = hmac.new(self._keys[key_id], _canonical(claims), hashlib.sha256).digest()
        if not hmac.compare_digest(signature, expected):
            raise ValueError("validation evidence signature mismatch")

        department_id = claims["department_id"]
        revision = claims["implementation_revision"]
        suite = claims["test_suite_id"]
        if not isinstance(department_id, str) or not department_id.strip():
            raise ValueError("validation evidence department is invalid")
        if revision != self._revision or not isinstance(revision, str):
            raise ValueError("validation evidence revision does not match runtime")
        if not isinstance(suite, str) or not suite.strip():
            raise ValueError("validation evidence test suite is invalid")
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
    key_hex: str | None,
    expected_revision: str | None,
    now: datetime,
    allowed_departments: set[str],
) -> dict[str, VerifiedDepartmentValidation]:
    """Load runtime evidence; absent or invalid configuration returns no passes."""
    if not evidence_path or not key_id or not key_hex or not expected_revision:
        return {}
    try:
        key = bytes.fromhex(key_hex)
        verifier = DepartmentValidationEvidenceVerifier(
            {key_id: key}, expected_revision=expected_revision, now=now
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
