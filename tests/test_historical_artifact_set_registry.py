from __future__ import annotations

import hashlib
import json
from datetime import UTC, date, datetime, timedelta

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry
from akhand_arth.historical_artifact_parser import parse_and_bind_canonical_ohlcv_csv
from akhand_arth.historical_artifact_set_registry import (
    HistoricalArtifactSetRegistry,
    load_verified_artifact_set,
    run_verified_artifact_set_portfolio_research,
)
from akhand_arth.immutable_artifact_store import ImmutableArtifactStore

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def add_session_evidence(tmp_path, registry, symbol, day, close, fx_as_of=None):
    source_id = f"nse_{symbol.lower()}"
    session_id = day.isoformat()
    timestamp = f"{day.isoformat()}T09:15:00+05:30"
    artifact = (
        "timestamp,session_id,is_complete,open,high,low,close,volume\n"
        f"{timestamp},{session_id},true,{close - 1},{close + 1},"
        f"{close - 2},{close},1000\n"
    ).encode()
    manifest = {
        "provider": "Test Exchange",
        "instrument_id": symbol,
        "portfolio_symbol": symbol,
        "session_timezone": "Asia/Kolkata",
        "currency": "INR",
        "fx_to_inr": 1.0,
        "fx_as_of": (fx_as_of or day).isoformat(),
        "entitlement_verified": True,
        "adjusted": True,
        "timeframe": "1m",
        "session_id": session_id,
        "schema_version": "1",
        "retrieved_at": timestamp,
        "record_count": 1,
        "byte_size": len(artifact),
        "sha256": hashlib.sha256(artifact).hexdigest(),
    }
    parsed = parse_and_bind_canonical_ohlcv_csv(artifact, manifest)
    namespace = hashlib.sha256(source_id.encode()).hexdigest()[:16]
    stored = ImmutableArtifactStore(tmp_path / "artifacts" / namespace).put(
        artifact,
        metadata={
            "source_id": source_id,
            "manifest": manifest,
            "lineage_id": parsed["lineage_id"],
        },
    )
    digest = hashlib.sha256(
        json.dumps(
            {source_id: stored["sha256"]},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
        ).encode()
    ).hexdigest()
    evidence_id = f"cert-{symbol}-{day.isoformat()}"
    registry.record({
        "certification_id": evidence_id,
        "status": "certified_for_research",
        "authority_authenticated": True,
        "research_only": True,
        "live_trading_enabled": False,
        "dataset_sha256": digest,
        "expires_at": (NOW + timedelta(days=30)).isoformat(),
        "source_diagnostics": {
            source_id: {
                "status": "verified",
                "storage_status": "verified",
                "calendar_signature_status": "verified",
                "missing_record_count": 0,
                "reconciliation_conflict_count": 0,
                "sha256": stored["sha256"],
                "lineage_id": parsed["lineage_id"],
            }
        },
        "reconciliation_diagnostics": {
            "status": "matched",
            "missing_records": [],
            "conflicts": [],
        },
    })
    return evidence_id


def make_complete_set(tmp_path):
    evidence = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    first = date(2026, 1, 5)
    second = date(2026, 1, 6)
    ids = [
        add_session_evidence(tmp_path, evidence, symbol, day, close)
        for symbol, day, close in (
            ("NIFTY", first, 100),
            ("GOLD", first, 200),
            ("NIFTY", second, 101),
            ("GOLD", second, 202),
        )
    ]
    sets = HistoricalArtifactSetRegistry(tmp_path / "artifact_sets.db")
    sets.record_set(
        evidence,
        set_id="portfolio-january-sample",
        component_evidence_ids=ids,
        expected_sessions={
            "NIFTY": [first, second],
            "GOLD": [first, second],
        },
        expires_at=NOW + timedelta(days=7),
    )
    return evidence, sets, ids


def test_artifact_set_loads_complete_verified_multi_session_coverage(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    result = load_verified_artifact_set(
        sets,
        evidence,
        artifact_root=tmp_path / "artifacts",
        set_id="portfolio-january-sample",
        now=NOW,
    )
    assert result["authorized"] is True
    assert result["status"] == "verified_complete_session_set"
    assert set(result["sessions"]) == {"2026-01-05", "2026-01-06"}
    assert result["sessions"]["2026-01-05"]["NIFTY"]["bars"][0]["close"] == 100
    assert result["broker_orders_enabled"] is False


def test_artifact_set_blocks_missing_session_component(tmp_path):
    evidence = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    first = date(2026, 1, 5)
    second = date(2026, 1, 6)
    ids = [
        add_session_evidence(tmp_path, evidence, "NIFTY", first, 100),
        add_session_evidence(tmp_path, evidence, "GOLD", first, 200),
        add_session_evidence(tmp_path, evidence, "NIFTY", second, 101),
    ]
    sets = HistoricalArtifactSetRegistry(tmp_path / "artifact_sets.db")
    sets.record_set(
        evidence,
        set_id="incomplete",
        component_evidence_ids=ids,
        expected_sessions={"NIFTY": [first, second], "GOLD": [first, second]},
        expires_at=NOW + timedelta(days=7),
    )
    result = load_verified_artifact_set(
        sets, evidence, artifact_root=tmp_path / "artifacts",
        set_id="incomplete", now=NOW,
    )
    assert result["authorized"] is False
    assert "session coverage mismatch" in result["reasons"][0]


def test_artifact_set_blocks_component_artifact_tampering(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    record = evidence.get_evidence("cert-NIFTY-2026-01-05")
    source_id = "nse_nifty"
    digest = record["source_diagnostics"][source_id]["sha256"]
    namespace = hashlib.sha256(source_id.encode()).hexdigest()[:16]
    artifact_path = tmp_path / "artifacts" / namespace / digest[:2] / digest
    artifact_path.chmod(0o644)
    artifact_path.write_bytes(artifact_path.read_bytes() + b"tampered")
    result = load_verified_artifact_set(
        sets, evidence, artifact_root=tmp_path / "artifacts",
        set_id="portfolio-january-sample", now=NOW,
    )
    assert result["authorized"] is False
    assert "artifact verification failed" in result["reasons"][0]



def test_verified_artifact_set_runs_daily_portfolio_research(tmp_path):
    evidence = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    sessions = []
    day = date(2026, 1, 5)
    while len(sessions) < 61:
        if day.weekday() < 5:
            sessions.append(day)
        day += timedelta(days=1)

    component_ids = []
    for index, session_day in enumerate(sessions):
        component_ids.append(
            add_session_evidence(
                tmp_path, evidence, "NIFTY", session_day,
                100 + index * 0.5 + (index % 4) * 0.2,
            )
        )
        component_ids.append(
            add_session_evidence(
                tmp_path, evidence, "GOLD", session_day,
                200 + index * 0.3 + (index % 5) * 0.25,
            )
        )

    sets = HistoricalArtifactSetRegistry(tmp_path / "artifact_sets.db")
    sets.record_set(
        evidence,
        set_id="complete-60-return-observations",
        component_evidence_ids=component_ids,
        expected_sessions={"NIFTY": sessions, "GOLD": sessions},
        expires_at=NOW + timedelta(days=7),
    )
    result = run_verified_artifact_set_portfolio_research(
        sets,
        evidence,
        artifact_root=tmp_path / "artifacts",
        set_id="complete-60-return-observations",
        now=NOW,
    )
    assert result["authorized"] is True
    snapshot = result["portfolio_snapshot"]
    assert snapshot.validation.eligible is True
    assert snapshot.validation.common_return_observations == 60
    assert snapshot.bar_count == 122
    assert set(snapshot.allocation.weights) == {"GOLD", "NIFTY"}
    assert result["broker_orders_enabled"] is False



def test_artifact_set_record_is_idempotent_and_rejects_conflicting_reuse(tmp_path):
    evidence, sets, ids = make_complete_set(tmp_path)
    first = sets.record_set(
        evidence,
        set_id="portfolio-january-sample",
        component_evidence_ids=ids,
        expected_sessions={
            "NIFTY": [date(2026, 1, 5), date(2026, 1, 6)],
            "GOLD": [date(2026, 1, 5), date(2026, 1, 6)],
        },
        expires_at=NOW + timedelta(days=7),
    )
    assert first["status"] == "already_recorded"
    assert sets.get_set("portfolio-january-sample")["research_only"] is True
    try:
        sets.record_set(
            evidence,
            set_id="portfolio-january-sample",
            component_evidence_ids=ids,
            expected_sessions={"NIFTY": [date(2026, 1, 5)]},
            expires_at=NOW + timedelta(days=7),
        )
    except ValueError as exc:
        assert "different artifact set" in str(exc)
    else:
        raise AssertionError("conflicting set ID reuse must be rejected")


def test_artifact_set_rejects_duplicate_or_naive_inputs(tmp_path):
    evidence, _, ids = make_complete_set(tmp_path)
    sets = HistoricalArtifactSetRegistry(tmp_path / "new_sets.db")
    try:
        sets.record_set(
            evidence,
            set_id="duplicate",
            component_evidence_ids=[ids[0], ids[0]],
            expected_sessions={"NIFTY": [date(2026, 1, 5)]},
            expires_at=NOW + timedelta(days=7),
        )
    except ValueError as exc:
        assert "unique" in str(exc)
    else:
        raise AssertionError("duplicate evidence IDs must be rejected")
    try:
        sets.record_set(
            evidence,
            set_id="naive",
            component_evidence_ids=ids,
            expected_sessions={"NIFTY": [date(2026, 1, 5)]},
            expires_at=datetime(2026, 12, 27),
        )
    except ValueError as exc:
        assert "timezone-aware" in str(exc)
    else:
        raise AssertionError("naive expiry must be rejected")


def test_artifact_set_loader_blocks_expired_set(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    record = sets.get_set("portfolio-january-sample")
    assert record is not None
    result = load_verified_artifact_set(
        sets,
        evidence,
        artifact_root=tmp_path / "artifacts",
        set_id="portfolio-january-sample",
        now=NOW + timedelta(days=8),
    )
    assert result["authorized"] is False
    assert "expired" in result["reasons"][0]


def test_portfolio_adapter_rejects_invalid_observation_threshold(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    result = run_verified_artifact_set_portfolio_research(
        sets,
        evidence,
        artifact_root=tmp_path / "artifacts",
        set_id="portfolio-january-sample",
        now=NOW,
        minimum_return_observations=1,
    )
    assert result["authorized"] is False
    assert "integer >= 2" in result["reasons"][0]


def test_portfolio_adapter_blocks_stale_fx_for_session(tmp_path):
    evidence = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    first = date(2026, 1, 5)
    ids = [
        add_session_evidence(
            tmp_path, evidence, "NIFTY", first, 100,
            fx_as_of=first - timedelta(days=6),
        ),
        add_session_evidence(tmp_path, evidence, "GOLD", first, 200),
    ]
    sets = HistoricalArtifactSetRegistry(tmp_path / "artifact_sets.db")
    sets.record_set(
        evidence,
        set_id="stale-fx",
        component_evidence_ids=ids,
        expected_sessions={"NIFTY": [first], "GOLD": [first]},
        expires_at=NOW + timedelta(days=7),
    )
    result = run_verified_artifact_set_portfolio_research(
        sets,
        evidence,
        artifact_root=tmp_path / "artifacts",
        set_id="stale-fx",
        now=NOW,
        minimum_return_observations=2,
    )
    assert result["authorized"] is False
    assert "FX rate is future-dated or stale" in result["reasons"][0]



def test_artifact_set_registry_detects_malformed_event_payload(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    with sets._connect() as db:
        db.execute("DROP TRIGGER artifact_sets_no_update")
        db.execute(
            "UPDATE artifact_sets SET payload_json=? WHERE set_id=?",
            ("{malformed", "portfolio-january-sample"),
        )
    result = sets.verify_chain()
    assert result == {"status": "mismatch", "failed_sequence": 1}


def test_artifact_set_registry_detects_noncanonical_event_payload(tmp_path):
    evidence, sets, _ = make_complete_set(tmp_path)
    with sets._connect() as db:
        db.execute("DROP TRIGGER artifact_sets_no_update")
        row = db.execute(
            "SELECT payload_json FROM artifact_sets WHERE set_id=?",
            ("portfolio-january-sample",),
        ).fetchone()
        payload = json.loads(row["payload_json"])
        db.execute(
            "UPDATE artifact_sets SET payload_json=? WHERE set_id=?",
            (json.dumps(payload, indent=2), "portfolio-january-sample"),
        )
    result = sets.verify_chain()
    assert result == {"status": "mismatch", "failed_sequence": 1}
