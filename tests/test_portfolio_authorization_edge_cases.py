from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.portfolio_data_authorization import authorize_portfolio_dataset

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
DIGEST = "a" * 64


def evidence():
    return {
        "status": "certified_for_research",
        "certification_id": "edge-cert",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": DIGEST,
        "expires_at": (NOW + timedelta(days=1)).isoformat(),
        "source_diagnostics": {
            "feed": {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
            }
        },
        "reconciliation_diagnostics": {
            "status": "passed",
            "missing_record_count": 0,
            "conflict_count": 0,
        },
    }


@pytest.mark.parametrize("value", [None, [], "not-a-mapping", 7])
def test_authorization_rejects_non_mapping_evidence(value):
    result = authorize_portfolio_dataset(
        value, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert "mapping" in result["reasons"][0]


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("status", "pending"),
        ("research_only", False),
        ("live_trading_enabled", True),
        ("authority_authenticated", False),
        ("certification_id", " "),
    ],
)
def test_authorization_rejects_invalid_certification_envelope(field, value):
    item = evidence()
    item[field] = value
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert result["reasons"]


@pytest.mark.parametrize("digest", ["", "A" * 64, "g" * 64, None, 123])
def test_authorization_rejects_malformed_requested_digest(digest):
    result = authorize_portfolio_dataset(
        evidence(), dataset_sha256=digest, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert any("SHA-256" in reason for reason in result["reasons"])


@pytest.mark.parametrize(
    "expiry",
    ["not-a-date", "2026-12-28T12:00:00", None, ""],
)
def test_authorization_rejects_invalid_expiry(expiry):
    item = evidence()
    item["expires_at"] = expiry
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert any("expiry" in reason for reason in result["reasons"])


@pytest.mark.parametrize(
    "source_report",
    [
        None,
        [],
        {"status": "pending"},
        {
            "status": "verified",
            "storage_status": "verified",
            "signature_status": "pending",
            "missing_record_count": 0,
            "reconciliation_conflict_count": 0,
        },
        {
            "status": "verified",
            "storage_status": "verified",
            "calendar_signature_status": "verified",
            "missing_record_count": True,
            "reconciliation_conflict_count": 0,
        },
    ],
)
def test_authorization_rejects_bad_source_diagnostics(source_report):
    item = evidence()
    item["source_diagnostics"] = {"feed": source_report}
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert result["reasons"]


@pytest.mark.parametrize(
    "reconciliation",
    [
        None,
        [],
        {"status": "pending", "missing_record_count": 0, "conflict_count": 0},
        {"status": "passed", "missing_record_count": 1, "conflict_count": 0},
        {"status": "passed", "missing_record_count": 0, "conflict_count": False},
    ],
)
def test_authorization_rejects_bad_reconciliation_diagnostics(reconciliation):
    item = evidence()
    item["reconciliation_diagnostics"] = reconciliation
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert not result["authorized"]
    assert result["reasons"]


def test_authorization_rejects_invalid_source_entries_and_unverified_chain():
    item = evidence()
    item["source_diagnostics"] = {"": {}, "valid": "not-a-report"}
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=False
    )
    assert not result["authorized"]
    assert any("audit chain" in reason for reason in result["reasons"])
    assert any("invalid entry" in reason for reason in result["reasons"])


def test_authorization_accepts_legacy_signature_status_alias():
    item = evidence()
    report = item["source_diagnostics"]["feed"]
    report.pop("calendar_signature_status")
    report["signature_status"] = "verified"
    result = authorize_portfolio_dataset(
        item, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"]
    assert result["execution_scope"] == "paper_or_research_only"
    assert result["live_trading_enabled"] is False
