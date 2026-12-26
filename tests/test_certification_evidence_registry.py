from __future__ import annotations

import sqlite3

import pytest

from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry


def _report(certification_id: str, status: str = "certified_for_research") -> dict:
    return {
        "certification_id": certification_id,
        "status": status,
        "reason": "test evidence",
        "source_count": 2,
        "source_gate_count_passed": 2 if status == "certified_for_research" else 1,
        "reconciliation_status": "matched" if status == "certified_for_research" else "mismatch",
        "research_only": True,
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "canonical_source_selected": None,
    }


def test_record_is_idempotent_and_chain_verifies(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    first = registry.record(_report("cert-001"))
    repeated = registry.record(_report("cert-001"))
    assert first["status"] == "recorded"
    assert repeated["status"] == "already_recorded"
    assert repeated["event_hash"] == first["event_hash"]
    assert registry.verify_chain()["status"] == "verified"
    assert registry.verify_chain()["verified_records"] == 1


def test_dashboard_counts_certified_and_blocked_records(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record(_report("cert-001"))
    registry.record(_report("cert-002", "blocked"))
    snapshot = registry.dashboard_snapshot()
    assert snapshot["total_certifications"] == 2
    assert snapshot["certified_for_research"] == 1
    assert snapshot["blocked"] == 1
    assert snapshot["certification_pass_rate"] == 0.5
    assert snapshot["live_trading_enabled"] is False


def test_update_and_delete_are_rejected(tmp_path) -> None:
    path = tmp_path / "evidence.db"
    registry = CertificationEvidenceRegistry(path)
    registry.record(_report("cert-001"))
    with sqlite3.connect(path) as connection:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE certification_evidence SET payload_json = '{}' WHERE sequence = 1"
            )
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("DELETE FROM certification_evidence WHERE sequence = 1")


def test_modified_event_hash_is_detected(tmp_path) -> None:
    path = tmp_path / "evidence.db"
    registry = CertificationEvidenceRegistry(path)
    registry.record(_report("cert-001"))
    with sqlite3.connect(path) as connection:
        connection.execute("DROP TRIGGER evidence_no_update")
        connection.execute(
            "UPDATE certification_evidence SET event_hash = ? WHERE sequence = 1",
            ("f" * 64,),
        )
    result = registry.verify_chain()
    assert result["status"] == "mismatch"
    assert result["failed_sequence"] == 1


def test_live_trading_evidence_is_rejected(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    report = _report("cert-unsafe")
    report["live_trading_enabled"] = True
    with pytest.raises(ValueError, match="live_trading_enabled=false"):
        registry.record(report)


def test_conflicting_evidence_for_same_id_is_rejected(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    registry.record(_report("cert-001"))
    conflicting = _report("cert-001")
    conflicting["reason"] = "different"
    with pytest.raises(ValueError, match="different evidence"):
        registry.record(conflicting)


def test_dashboard_limit_is_bounded(tmp_path) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    with pytest.raises(ValueError, match="from 1 to 500"):
        registry.dashboard_snapshot(limit=0)


def test_registry_closes_every_sqlite_connection(tmp_path, monkeypatch) -> None:
    registry = CertificationEvidenceRegistry(tmp_path / "evidence.db")
    original_connect = registry._connect
    opened = []

    def tracked_connect():
        connection = original_connect()
        opened.append(connection)
        return connection

    monkeypatch.setattr(registry, "_connect", tracked_connect)
    registry.record(_report("cert-close-001"))
    assert registry.get_evidence("cert-close-001") is not None
    assert registry.verify_chain()["status"] == "verified"
    registry.dashboard_snapshot()

    assert len(opened) == 4
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed"):
            connection.execute("SELECT 1")
