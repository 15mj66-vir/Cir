from datetime import UTC, datetime, timedelta

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from akhand_arth.department_validation import (
    DepartmentValidationEvidenceVerifier,
    load_verified_department_results,
    public_key_hex_from_private,
    sign_validation_evidence,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
PRIVATE = bytes(range(32))
PUBLIC = Ed25519PrivateKey.from_private_bytes(PRIVATE).public_key().public_bytes(
    encoding=serialization.Encoding.Raw,
    format=serialization.PublicFormat.Raw,
)
REVISION = "a" * 40


def claims(**changes):
    value = {
        "department_id": "core-research",
        "implementation_revision": REVISION,
        "test_suite_id": "department-validation-v1",
        "result": "passed",
        "issued_at": (NOW - timedelta(minutes=2)).isoformat(),
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "key_id": "ci-validation-v1",
    }
    return value | changes


def verifier():
    return DepartmentValidationEvidenceVerifier(
        {"ci-validation-v1": PUBLIC},
        expected_revision=REVISION,
        now=NOW,
    )


def test_accepts_signed_current_revision_pass():
    item = verifier().verify(sign_validation_evidence(claims(), private_key=PRIVATE))
    assert item.department_id == "core-research"
    assert item.implementation_revision == REVISION


@pytest.mark.parametrize(
    "changes",
    [
        {"implementation_revision": "b" * 40},
        {"result": "failed"},
        {"test_suite_id": ""},
        {"expires_at": (NOW - timedelta(seconds=1)).isoformat()},
        {"issued_at": (NOW + timedelta(seconds=1)).isoformat()},
        {"issued_at": (NOW - timedelta(hours=25)).isoformat()},
    ],
)
def test_rejects_invalid_or_stale_signed_evidence(changes):
    with pytest.raises(ValueError):
        verifier().verify(sign_validation_evidence(claims(**changes), private_key=PRIVATE))


def test_rejects_tampering_and_unknown_key():
    signed = sign_validation_evidence(claims(), private_key=PRIVATE)
    with pytest.raises(ValueError, match="signature mismatch"):
        verifier().verify(signed | {"result": "failed"})
    signed["key_id"] = "unknown"
    with pytest.raises(ValueError, match="key is unknown"):
        verifier().verify(signed)


def test_rejects_naive_timestamps():
    with pytest.raises(ValueError, match="timezone-aware"):
        verifier().verify(
            sign_validation_evidence(
                claims(issued_at="2026-12-20T11:00:00"), private_key=PRIVATE
            )
        )


def test_loader_fails_closed_when_config_missing(tmp_path):
    assert load_verified_department_results(
        None,
        key_id=None,
        public_key_hex=None,
        expected_revision=None,
        now=NOW,
        allowed_departments={"core-research"},
    ) == {}


def test_loader_verifies_allowlisted_unique_department_records(tmp_path):
    import json

    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps([sign_validation_evidence(claims(), private_key=PRIVATE)]),
        encoding="utf-8",
    )
    result = load_verified_department_results(
        path,
        key_id="ci-validation-v1",
        public_key_hex=PUBLIC.hex(),
        expected_revision=REVISION,
        now=NOW,
        allowed_departments={"core-research"},
    )
    assert set(result) == {"core-research"}


def test_loader_rejects_unknown_or_duplicate_departments(tmp_path):
    import json

    path = tmp_path / "evidence.json"
    signed = sign_validation_evidence(claims(), private_key=PRIVATE)
    path.write_text(json.dumps([signed, signed]), encoding="utf-8")
    result = load_verified_department_results(
        path,
        key_id="ci-validation-v1",
        public_key_hex=PUBLIC.hex(),
        expected_revision=REVISION,
        now=NOW,
        allowed_departments={"core-research"},
    )
    assert result == {}


def test_public_key_derivation_does_not_expose_private_key():
    assert public_key_hex_from_private(PRIVATE) == PUBLIC.hex()
    with pytest.raises(ValueError, match="exactly 32"):
        public_key_hex_from_private(b"short")
