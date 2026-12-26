from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from akhand_arth import historical_artifact_parser, immutable_artifact_store
from akhand_arth.portfolio_data_authorization import load_authorized_portfolio_artifacts

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
ARTIFACT = b"timestamp,session_id,is_complete,open,high,low,close,volume\n"
ARTIFACT_SHA = hashlib.sha256(ARTIFACT).hexdigest()


def setup_registry(tmp_path):
    dataset_digest = hashlib.sha256(
        json.dumps(
            {"feed": ARTIFACT_SHA},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode("utf-8")
    ).hexdigest()
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record({
        "certification_id": "loader-edge-cert",
        "status": "certified_for_research",
        "research_only": True,
        "live_trading_enabled": False,
        "authority_authenticated": True,
        "dataset_sha256": dataset_digest,
        "expires_at": (NOW + timedelta(days=1)).isoformat(),
        "source_diagnostics": {
            "feed": {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
                "sha256": ARTIFACT_SHA,
                "lineage_id": "lineage-1",
            }
        },
        "reconciliation_diagnostics": {
            "status": "matched",
            "missing_records": [],
            "conflicts": [],
        },
    })
    return registry, dataset_digest


def patch_loader(monkeypatch, *, snapshot=None, parsed=None, parse_error=None):
    metadata = {
        "source_id": "feed",
        "manifest": {"schema_version": "1"},
    }
    result = snapshot or {
        "status": "verified",
        "metadata": metadata,
        "artifact": ARTIFACT,
    }
    monkeypatch.setattr(
        immutable_artifact_store.ImmutableArtifactStore,
        "read_verified",
        lambda self, digest: result,
    )

    def parse(artifact, manifest):
        if parse_error:
            raise parse_error
        return parsed or {
            "artifact_sha256": ARTIFACT_SHA,
            "lineage_id": "lineage-1",
            "bars": [{"close": 100}],
        }

    monkeypatch.setattr(
        historical_artifact_parser,
        "parse_and_bind_canonical_ohlcv_csv",
        parse,
    )


def load(registry, digest, tmp_path):
    return load_authorized_portfolio_artifacts(
        registry,
        artifact_root=tmp_path / "artifacts",
        evidence_id="loader-edge-cert",
        dataset_sha256=digest,
        now=NOW,
    )


def test_loader_blocks_unverified_immutable_snapshot(monkeypatch, tmp_path):
    registry, digest = setup_registry(tmp_path)
    patch_loader(monkeypatch, snapshot={"status": "missing", "reason": "not found"})
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert "verification failed" in result["reasons"][0]


def test_loader_blocks_wrong_source_namespace_and_missing_manifest(monkeypatch, tmp_path):
    registry, digest = setup_registry(tmp_path)
    patch_loader(
        monkeypatch,
        snapshot={
            "status": "verified",
            "metadata": {"source_id": "other", "manifest": {"schema_version": "1"}},
            "artifact": ARTIFACT,
        },
    )
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert "namespace binding" in result["reasons"][0]

    patch_loader(
        monkeypatch,
        snapshot={
            "status": "verified",
            "metadata": {"source_id": "feed"},
            "artifact": ARTIFACT,
        },
    )
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert "manifest is missing" in result["reasons"][0]


def test_loader_blocks_parser_exception_and_digest_mismatch(monkeypatch, tmp_path):
    registry, digest = setup_registry(tmp_path)
    patch_loader(monkeypatch, parse_error=ValueError("bad schema"))
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert "canonical parse failed" in result["reasons"][0]

    patch_loader(monkeypatch, parsed={
        "artifact_sha256": "b" * 64,
        "lineage_id": "lineage-1",
        "bars": [{"close": 100}],
    })
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert "parsed digest differs" in result["reasons"][0]


@pytest.mark.parametrize(
    ("parsed", "message"),
    [
        (
            {"artifact_sha256": ARTIFACT_SHA, "lineage_id": "wrong", "bars": [{"close": 100}]},
            "lineage differs",
        ),
        (
            {"artifact_sha256": ARTIFACT_SHA, "lineage_id": "lineage-1", "bars": []},
            "contains no bars",
        ),
    ],
)
def test_loader_blocks_lineage_mismatch_and_empty_artifact(
    monkeypatch, tmp_path, parsed, message
):
    registry, digest = setup_registry(tmp_path)
    patch_loader(monkeypatch, parsed=parsed)
    result = load(registry, digest, tmp_path)
    assert not result["authorized"]
    assert message in result["reasons"][0]


def test_loader_returns_only_verified_source_provenance(monkeypatch, tmp_path):
    registry, digest = setup_registry(tmp_path)
    patch_loader(monkeypatch)
    result = load(registry, digest, tmp_path)
    assert result["authorized"]
    assert result["sources"]["feed"]["lineage_id"] == "lineage-1"
    assert result["sources"]["feed"]["bars"] == [{"close": 100}]
    assert result["live_trading_enabled"] is False
    assert result["broker_orders_enabled"] is False
