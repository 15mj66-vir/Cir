from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from akhand_arth.historical_artifact_parser import parse_and_bind_canonical_ohlcv_csv
from akhand_arth.immutable_artifact_store import ImmutableArtifactStore
from akhand_arth.portfolio_data_authorization import load_authorized_portfolio_artifacts

ARTIFACT = (
    b"timestamp,session_id,is_complete,open,high,low,close,volume\n"
    b"2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\n"
)
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def make_registered_artifact(tmp_path):
    source_id = "nse_feed"
    artifact_root = tmp_path / "artifacts"
    namespace = hashlib.sha256(source_id.encode()).hexdigest()[:16]
    store = ImmutableArtifactStore(artifact_root / namespace)
    manifest = {
        "provider": "Test Exchange",
        "instrument_id": "NIFTY",
        "portfolio_symbol": "NIFTY",
        "session_timezone": "Asia/Kolkata",
        "currency": "INR",
        "fx_to_inr": 1.0,
        "fx_as_of": "2026-01-05",
        "entitlement_verified": True,
        "adjusted": True,
        "timeframe": "1m",
        "session_id": "S1",
        "schema_version": "1",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "record_count": 1,
        "byte_size": len(ARTIFACT),
        "sha256": hashlib.sha256(ARTIFACT).hexdigest(),
    }
    parsed = parse_and_bind_canonical_ohlcv_csv(ARTIFACT, manifest)
    stored = store.put(
        ARTIFACT,
        metadata={
            "source_id": source_id,
            "manifest": manifest,
            "lineage_id": parsed["lineage_id"],
        },
    )
    source_diagnostics = {
        source_id: {
            "status": "verified",
            "storage_status": "verified",
            "calendar_signature_status": "verified",
            "missing_record_count": 0,
            "reconciliation_conflict_count": 0,
            "sha256": stored["sha256"],
            "lineage_id": parsed["lineage_id"],
        }
    }
    dataset_digest = hashlib.sha256(
        json.dumps(
            {source_id: stored["sha256"]},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record({
        "certification_id": "cert-authorized-loader",
        "status": "certified_for_research",
        "reason": "test evidence",
        "authority_authenticated": True,
        "research_only": True,
        "live_trading_enabled": False,
        "dataset_sha256": dataset_digest,
        "expires_at": (NOW + timedelta(hours=1)).isoformat(),
        "source_diagnostics": source_diagnostics,
        "reconciliation_diagnostics": {
            "status": "matched",
            "missing_records": [],
            "conflicts": [],
        },
    })
    return registry, artifact_root, dataset_digest, stored["artifact_path"]


def test_loader_returns_rows_only_from_registered_verified_artifact(tmp_path):
    registry, root, digest, _ = make_registered_artifact(tmp_path)
    result = load_authorized_portfolio_artifacts(
        registry,
        artifact_root=root,
        evidence_id="cert-authorized-loader",
        dataset_sha256=digest,
        now=NOW,
    )
    assert result["authorized"] is True
    assert result["broker_orders_enabled"] is False
    source = result["sources"]["nse_feed"]
    assert source["bars"][0]["close"] == 100
    assert source["artifact_sha256"] == hashlib.sha256(ARTIFACT).hexdigest()


def test_loader_blocks_artifact_bytes_changed_after_certification(tmp_path):
    registry, root, digest, artifact_path = make_registered_artifact(tmp_path)
    Path(artifact_path).chmod(0o644)
    with open(artifact_path, "wb") as handle:
        handle.write(ARTIFACT + b"tampered")
    result = load_authorized_portfolio_artifacts(
        registry,
        artifact_root=root,
        evidence_id="cert-authorized-loader",
        dataset_sha256=digest,
        now=NOW,
    )
    assert result["authorized"] is False
    assert result["status"] == "blocked"
    assert result["sources"] == {}
    assert "verification failed" in result["reasons"][0]


def test_loader_blocks_expired_certification_before_reading_artifacts(tmp_path):
    registry, root, digest, _ = make_registered_artifact(tmp_path)
    result = load_authorized_portfolio_artifacts(
        registry,
        artifact_root=root,
        evidence_id="cert-authorized-loader",
        dataset_sha256=digest,
        now=NOW + timedelta(hours=2),
    )
    assert result["authorized"] is False
    assert result["sources"] == {}



def test_daily_portfolio_adapter_blocks_partial_asset_universe(tmp_path):
    from akhand_arth.portfolio_data_authorization import (
        run_authorized_daily_portfolio_research,
    )

    registry, root, digest, _ = make_registered_artifact(tmp_path)
    result = run_authorized_daily_portfolio_research(
        registry,
        artifact_root=root,
        evidence_id="cert-authorized-loader",
        dataset_sha256=digest,
        now=NOW,
        symbols=("NIFTY", "GOLD"),
        expected_sessions={
            "NIFTY": [datetime(2026, 1, 5).date()],
            "GOLD": [datetime(2026, 1, 5).date()],
        },
    )
    assert result["authorized"] is False
    assert result["portfolio_snapshot"] is None
    assert result["broker_orders_enabled"] is False
    assert "do not cover every selected symbol" in result["reasons"][0]


def test_daily_portfolio_adapter_rejects_non_tuple_symbol_input(tmp_path):
    from akhand_arth.portfolio_data_authorization import (
        run_authorized_daily_portfolio_research,
    )

    registry, root, digest, _ = make_registered_artifact(tmp_path)
    result = run_authorized_daily_portfolio_research(
        registry,
        artifact_root=root,
        evidence_id="cert-authorized-loader",
        dataset_sha256=digest,
        now=NOW,
        symbols=["NIFTY", "GOLD"],
        expected_sessions={"NIFTY": [], "GOLD": []},
    )
    assert result["authorized"] is False
    assert "tuple" in result["reasons"][0]
