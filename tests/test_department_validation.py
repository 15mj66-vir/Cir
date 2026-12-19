from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.department_validation import (
    DepartmentValidationEvidenceVerifier,
    load_verified_department_results,
    sign_validation_evidence,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
KEY = b"v" * 32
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


def verifier(**changes):
    return DepartmentValidationEvidenceVerifier(
        {"ci-validation-v1": KEY},
        expected_revision=REVISION,
        now=NOW,
    )


def test_accepts_signed_current_revision_pass():
    item = verifier().verify(sign_validation_evidence(claims(), key=KEY))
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
        verifier().verify(sign_validation_evidence(claims(**changes), key=KEY))


def test_rejects_tampering_and_unknown_key():
    signed = sign_validation_evidence(claims(), key=KEY)
    with pytest.raises(ValueError, match="signature mismatch"):
        verifier().verify(signed | {"result": "failed"})
    signed["key_id"] = "unknown"
    with pytest.raises(ValueError, match="key is unknown"):
        verifier().verify(signed)


def test_rejects_naive_timestamps():
    with pytest.raises(ValueError, match="timezone-aware"):
        verifier().verify(
            sign_validation_evidence(
                claims(issued_at="2026-12-20T11:00:00"), key=KEY
            )
        )


def test_loader_fails_closed_when_config_missing(tmp_path):
    assert load_verified_department_results(
        None,
        key_id=None,
        key_hex=None,
        expected_revision=None,
        now=NOW,
        allowed_departments={"core-research"},
    ) == {}


def test_loader_verifies_allowlisted_unique_department_records(tmp_path):
    import json

    path = tmp_path / "evidence.json"
    path.write_text(
        json.dumps([sign_validation_evidence(claims(), key=KEY)]),
        encoding="utf-8",
    )
    result = load_verified_department_results(
        path,
        key_id="ci-validation-v1",
        key_hex=KEY.hex(),
        expected_revision=REVISION,
        now=NOW,
        allowed_departments={"core-research"},
    )
    assert set(result) == {"core-research"}


def test_loader_rejects_unknown_or_duplicate_departments(tmp_path):
    import json

    path = tmp_path / "evidence.json"
    signed = sign_validation_evidence(claims(), key=KEY)
    path.write_text(json.dumps([signed, signed]), encoding="utf-8")
    result = load_verified_department_results(
        path,
        key_id="ci-validation-v1",
        key_hex=KEY.hex(),
        expected_revision=REVISION,
        now=NOW,
        allowed_departments={"core-research"},
    )
    assert result == {}
