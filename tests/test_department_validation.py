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
PUBLIC = (
    Ed25519PrivateKey.from_private_bytes(PRIVATE)
    .public_key()
    .public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
)
REVISION = "a" * 40


def claims(**changes):
    value = {
        "department_id": "core-research",
        "implementation_revision": REVISION,
        "test_suite_id": "python-ci-3.11-3.13-crewai",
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
    assert item.test_suite_id == "python-ci-3.11-3.13-crewai"


@pytest.mark.parametrize(
    "changes",
    [
        {"implementation_revision": "b" * 40},
        {"result": "failed"},
        {"test_suite_id": ""},
        {"test_suite_id": "another-departments-suite"},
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
            sign_validation_evidence(claims(issued_at="2026-12-20T11:00:00"), private_key=PRIVATE)
        )


def test_loader_fails_closed_when_config_missing(tmp_path):
    assert (
        load_verified_department_results(
            None,
            key_id=None,
            public_key_hex=None,
            expected_revision=None,
            now=NOW,
            allowed_departments={"core-research"},
        )
        == {}
    )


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


def test_signer_rejects_invalid_private_key_and_claim_schema():
    with pytest.raises(ValueError, match="exactly 32"):
        sign_validation_evidence(claims(), private_key=b"bad")
    with pytest.raises(ValueError, match="field set"):
        sign_validation_evidence({"department_id": "core-research"}, private_key=PRIVATE)


def test_verifier_rejects_invalid_configuration():
    with pytest.raises(ValueError, match="40-character"):
        DepartmentValidationEvidenceVerifier(
            {"ci-validation-v1": PUBLIC}, expected_revision="short", now=NOW
        )
    with pytest.raises(ValueError, match="timezone-aware"):
        DepartmentValidationEvidenceVerifier(
            {"ci-validation-v1": PUBLIC},
            expected_revision=REVISION,
            now=datetime(2026, 12, 20, 12, 0),
        )
    with pytest.raises(ValueError, match="public keys"):
        DepartmentValidationEvidenceVerifier(
            {"ci-validation-v1": b"short"}, expected_revision=REVISION, now=NOW
        )


def test_verifier_rejects_malformed_records_and_signatures():
    with pytest.raises(ValueError, match="object"):
        verifier().verify(None)
    with pytest.raises(ValueError, match="fields"):
        verifier().verify({"department_id": "core-research"})
    signed = sign_validation_evidence(claims(), private_key=PRIVATE)
    with pytest.raises(ValueError, match="encoding"):
        verifier().verify(signed | {"signature": "!"})


@pytest.mark.parametrize(
    "changes",
    [
        {"department_id": ""},
        {"test_suite_id": None},
        {"issued_at": 123},
        {"expires_at": (NOW + timedelta(hours=25)).isoformat()},
        {"expires_at": (NOW - timedelta(minutes=1)).isoformat()},
    ],
)
def test_verifier_rejects_invalid_claim_values(changes):
    with pytest.raises(ValueError):
        verifier().verify(sign_validation_evidence(claims(**changes), private_key=PRIVATE))


def test_loader_fails_closed_for_bad_key_file_and_unregistered_department(tmp_path):
    import json

    path = tmp_path / "evidence.json"
    path.write_text("not-json", encoding="utf-8")
    assert (
        load_verified_department_results(
            path,
            key_id="ci-validation-v1",
            public_key_hex=PUBLIC.hex(),
            expected_revision=REVISION,
            now=NOW,
            allowed_departments={"core-research"},
        )
        == {}
    )

    path.write_text(
        json.dumps(
            [
                sign_validation_evidence(
                    claims(department_id="unknown-department"), private_key=PRIVATE
                )
            ]
        ),
        encoding="utf-8",
    )
    assert (
        load_verified_department_results(
            path,
            key_id="ci-validation-v1",
            public_key_hex=PUBLIC.hex(),
            expected_revision=REVISION,
            now=NOW,
            allowed_departments={"core-research"},
        )
        == {}
    )

    assert (
        load_verified_department_results(
            path,
            key_id="ci-validation-v1",
            public_key_hex="not-hex",
            expected_revision=REVISION,
            now=NOW,
            allowed_departments={"core-research"},
        )
        == {}
    )
