from __future__ import annotations

from datetime import UTC, datetime, timedelta

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from akhand_arth.portfolio_data_authorization import (
    authorize_portfolio_dataset,
    authorize_registered_portfolio_dataset,
)

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
DIGEST = "a" * 64


def valid_evidence():
    return {
        "status": "certified_for_research",
        "certification_id": "cert-001",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": DIGEST,
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "source_diagnostics": {
            "nse_feed": {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
            },
            "vendor_feed": {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
            },
        },
        "reconciliation_diagnostics": {
            "status": "passed",
            "missing_record_count": 0,
            "conflict_count": 0,
        },
    }


def test_valid_certified_dataset_is_authorized_for_research_only():
    result = authorize_portfolio_dataset(
        valid_evidence(), dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"] is True
    assert result["execution_scope"] == "paper_or_research_only"
    assert result["live_trading_enabled"] is False
    assert result["broker_orders_enabled"] is False


def test_digest_mismatch_is_blocked():
    result = authorize_portfolio_dataset(
        valid_evidence(), dataset_sha256="b" * 64, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"] is False
    assert any("SHA-256" in reason for reason in result["reasons"])


def test_expired_or_missing_expiry_is_blocked():
    evidence = valid_evidence()
    evidence["expires_at"] = (NOW - timedelta(seconds=1)).isoformat()
    result = authorize_portfolio_dataset(
        evidence, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"] is False
    assert "certification has expired" in result["reasons"]
    evidence.pop("expires_at")
    result = authorize_portfolio_dataset(
        evidence, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"] is False


def test_missing_records_conflicts_unverified_source_and_bad_chain_are_blocked():
    evidence = valid_evidence()
    evidence["source_diagnostics"]["nse_feed"]["missing_record_count"] = 1
    evidence["source_diagnostics"]["vendor_feed"]["status"] = "pending"
    evidence["reconciliation_diagnostics"]["conflict_count"] = 1
    result = authorize_portfolio_dataset(
        evidence, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=False
    )
    assert result["authorized"] is False
    assert len(result["reasons"]) >= 4


def test_unauthenticated_or_live_enabled_evidence_is_blocked():
    evidence = valid_evidence()
    evidence["authority_authenticated"] = False
    evidence["live_trading_enabled"] = True
    result = authorize_portfolio_dataset(
        evidence, dataset_sha256=DIGEST, now=NOW, audit_chain_verified=True
    )
    assert result["authorized"] is False
    assert any("authority" in reason for reason in result["reasons"])
    assert any("live_trading_enabled" in reason for reason in result["reasons"])


def test_naive_clock_is_blocked():
    result = authorize_portfolio_dataset(
        valid_evidence(),
        dataset_sha256=DIGEST,
        now=datetime(2026, 12, 27, 12, 0),
        audit_chain_verified=True,
    )
    assert result["authorized"] is False


def test_registry_adapter_requires_persisted_digest_expiry_and_verified_chain(tmp_path):
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    source_digests = {"feed_a": "1" * 64, "feed_b": "2" * 64}
    import hashlib
    import json

    digest = hashlib.sha256(
        json.dumps(source_digests, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    registry.record({
        "certification_id": "registered-cert",
        "status": "certified_for_research",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": digest,
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "source_diagnostics": {
            source: {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
                "sha256": source_digests[source],
            }
            for source in source_digests
        },
        "reconciliation_diagnostics": {
            "status": "matched", "missing_records": [], "conflicts": []
        },
    })
    result = authorize_registered_portfolio_dataset(
        registry,
        evidence_id="registered-cert",
        dataset_sha256=digest,
        now=NOW,
    )
    assert result["authorized"] is True
    assert result["certification_id"] == "registered-cert"
    assert result["broker_orders_enabled"] is False

    denied = authorize_registered_portfolio_dataset(
        registry,
        evidence_id="registered-cert",
        dataset_sha256="f" * 64,
        now=NOW,
    )
    assert denied["authorized"] is False
    assert any("SHA-256" in reason for reason in denied["reasons"])


def test_registry_adapter_blocks_missing_or_expired_persisted_expiry(tmp_path):
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record({
        "certification_id": "no-expiry",
        "status": "certified_for_research",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": "a" * 64,
        "source_diagnostics": {},
        "reconciliation_diagnostics": {"status": "matched", "missing_records": [], "conflicts": []},
    })
    result = authorize_registered_portfolio_dataset(
        registry, evidence_id="no-expiry", dataset_sha256="a" * 64, now=NOW
    )
    assert result["authorized"] is False
    assert any("expiry" in reason for reason in result["reasons"])


def test_registry_adapter_recomputes_digest_from_immutable_source_hashes(tmp_path):
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record({
        "certification_id": "digest-mismatch",
        "status": "certified_for_research",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": "f" * 64,
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "source_diagnostics": {
            "feed_a": {"sha256": "1" * 64},
            "feed_b": {"sha256": "2" * 64},
        },
        "reconciliation_diagnostics": {
            "status": "matched", "missing_records": [], "conflicts": []
        },
    })
    result = authorize_registered_portfolio_dataset(
        registry, evidence_id="digest-mismatch", dataset_sha256="f" * 64, now=NOW
    )
    assert result["authorized"] is False
    assert any("source artifact digests" in reason for reason in result["reasons"])
