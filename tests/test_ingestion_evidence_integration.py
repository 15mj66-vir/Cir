from __future__ import annotations

from akhand_arth.certification_evidence_registry import (
    CertificationEvidenceRegistry,
    build_source_diagnostics,
    record_ingestion_result,
)


def test_pipeline_result_is_recorded_and_source_diagnostics_are_retained(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    result = {
        "status": "blocked",
        "reason": "one source failed storage gate",
        "research_only": True,
        "live_trading_enabled": False,
        "storage_reports": {
            "feed_a": {
                "status": "verified",
                "sha256": "a" * 64,
                "byte_size": 128,
                "record_count": 4,
                "lineage_id": "lineage-a",
            }
        },
        "signature_reports": {
            "feed_a": {
                "status": "verified",
                "signature_verified": True,
            }
        },
        "ingestion_issues": {"feed_b": "download timed out"},
        "certification": {
            "certification": {
                "source_reports": {
                    "feed_a": {
                        "status": "passed",
                        "quality": {"status": "passed", "issue_count": 0, "issues": []},
                        "session_integrity": {"status": "passed", "issue_count": 0, "issues": []},
                        "provenance": {"status": "verified"},
                    }
                },
                "reconciliation": {
                    "status": "review_required",
                    "missing_records": [
                        {"timestamp": "2026-01-05T09:16:00+00:00", "missing_sources": ["feed_b"]}
                    ],
                    "conflicts": [
                        {"source_values": {"feed_a": 100.0, "feed_b": 101.0}}
                    ],
                },
            }
        },
    }

    diagnostics = build_source_diagnostics(result)
    assert diagnostics["feed_a"]["record_count"] == 4
    assert diagnostics["feed_a"]["status"] == "verified"
    assert diagnostics["feed_a"]["structural_issue_count"] == 0
    assert diagnostics["feed_a"]["session_integrity_status"] == "passed"
    assert diagnostics["feed_b"]["status"] == "blocked"
    assert diagnostics["feed_b"]["missing_record_count"] == 1
    assert diagnostics["feed_a"]["reconciliation_conflict_count"] == 1
    assert diagnostics["feed_b"]["issue"] == "download timed out"

    first = record_ingestion_result(registry, result)
    retry = record_ingestion_result(registry, result)
    assert first["status"] == "recorded"
    assert retry["status"] == "already_recorded"

    snapshot = registry.dashboard_snapshot()
    evidence = snapshot["recent_evidence"][0]
    assert evidence["status"] == "blocked"
    assert evidence["source_diagnostics"]["feed_a"]["lineage_id"] == "lineage-a"
    assert evidence["source_diagnostics"]["feed_b"]["issue"] == "download timed out"
    assert evidence["reconciliation_diagnostics"]["status"] == "review_required"
    assert snapshot["live_trading_enabled"] is False


def test_pipeline_adapter_rejects_live_enabled_result(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    result = {
        "status": "blocked",
        "research_only": True,
        "live_trading_enabled": True,
    }
    try:
        record_ingestion_result(registry, result)
    except ValueError as exc:
        assert "live_trading_enabled=false" in str(exc)
    else:
        raise AssertionError("unsafe pipeline result must not be persisted")


def test_certified_pipeline_result_persists_artifact_set_digest_and_expiry(tmp_path) -> None:
    import hashlib
    import json

    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    source_digests = {"feed_a": "a" * 64, "feed_b": "b" * 64}
    result = {
        "status": "certified_for_research",
        "reason": "all gates passed",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "expires_at": "2027-01-01T00:00:00+00:00",
        "storage_reports": {
            source: {
                "status": "verified",
                "sha256": source_digests[source],
                "byte_size": 100,
                "record_count": 1,
                "lineage_id": f"lineage-{source}",
            }
            for source in source_digests
        },
        "signature_reports": {
            source: {"status": "verified", "signature_verified": True}
            for source in source_digests
        },
        "certification": {
            "status": "certified_for_research",
            "certification": {
                "source_reports": {
                    source: {
                        "status": "passed",
                        "quality": {"status": "passed", "issue_count": 0, "issues": []},
                        "session_integrity": {
                            "status": "passed", "issue_count": 0, "issues": []
                        },
                        "provenance": {"status": "verified"},
                    }
                    for source in source_digests
                },
                "reconciliation": {
                    "status": "matched",
                    "missing_records": [],
                    "conflicts": [],
                },
            },
        },
    }
    recorded = record_ingestion_result(registry, result)
    evidence = registry.get_evidence(recorded["evidence_id"])
    expected_digest = hashlib.sha256(
        json.dumps(source_digests, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    assert evidence is not None
    assert evidence["dataset_sha256"] == expected_digest
    assert evidence["expires_at"] == result["expires_at"]
    assert evidence["authority_authenticated"] is True
    assert evidence["source_diagnostics"]["feed_a"]["calendar_signature_status"] == "verified"
