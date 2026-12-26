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
        "certification": None,
    }

    diagnostics = build_source_diagnostics(result)
    assert diagnostics["feed_a"]["record_count"] == 4
    assert diagnostics["feed_a"]["status"] == "verified"
    assert diagnostics["feed_b"]["status"] == "blocked"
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
