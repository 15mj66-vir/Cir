"""Append-only SQLite evidence ledger and dashboard summaries."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections.abc import Mapping
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_GENESIS = "0" * 64
_ALLOWED_STATUSES = {"certified_for_research", "blocked"}


def _canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value,
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("evidence must be finite JSON-compatible data") from exc


def _event_hash(sequence: int, recorded_at: str, previous_hash: str, payload_json: str) -> str:
    value = {
        "sequence": sequence,
        "recorded_at": recorded_at,
        "previous_hash": previous_hash,
        "payload_json": payload_json,
    }
    return hashlib.sha256(_canonical_json(value).encode("utf-8")).hexdigest()


class CertificationEvidenceRegistry:
    """Persist research certification evidence in a verifiable hash chain."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    def _initialize(self) -> None:
        with closing(self._connect()) as connection, connection:
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript("""
                CREATE TABLE IF NOT EXISTS certification_evidence (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    evidence_id TEXT NOT NULL UNIQUE,
                    recorded_at TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS evidence_no_update
                BEFORE UPDATE ON certification_evidence
                BEGIN SELECT RAISE(ABORT, 'evidence ledger is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS evidence_no_delete
                BEFORE DELETE ON certification_evidence
                BEGIN SELECT RAISE(ABORT, 'evidence ledger is append-only'); END;
            """)

    @staticmethod
    def _normalize_report(report: Mapping[str, Any]) -> dict[str, Any]:
        if not isinstance(report, Mapping):
            raise ValueError("certification report must be a mapping")
        status = report.get("status")
        if status not in _ALLOWED_STATUSES:
            raise ValueError("unsupported certification status")
        if report.get("live_trading_enabled") is not False:
            raise ValueError("evidence must explicitly state live_trading_enabled=false")
        if report.get("research_only") is not True:
            raise ValueError("evidence must explicitly state research_only=true")
        nested = report.get("certification")
        evidence_id = report.get("certification_id")
        if not evidence_id and isinstance(nested, Mapping):
            evidence_id = nested.get("certification_id")
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("a stable certification_id is required")
        if status == "certified_for_research" and isinstance(nested, Mapping):
            if nested.get("status") != "certified_for_research":
                raise ValueError("outer status conflicts with nested certification status")
        payload = {
            "certification_id": evidence_id,
            "status": status,
            "reason": report.get("reason"),
            "source_count": report.get("source_count"),
            "source_gate_count_passed": report.get("source_gate_count_passed"),
            "reconciliation_status": report.get("reconciliation_status"),
            "authority_authenticated": report.get("authority_authenticated", False),
            "research_only": True,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
            "canonical_source_selected": None,
            "lineage": report.get("lineage"),
            "storage_reports": report.get("storage_reports"),
            "signature_reports": report.get("signature_reports"),
            "ingestion_issues": report.get("ingestion_issues"),
            "source_diagnostics": report.get("source_diagnostics"),
            "reconciliation_diagnostics": report.get("reconciliation_diagnostics"),
            "dataset_sha256": report.get("dataset_sha256"),
            "expires_at": report.get("expires_at"),
        }
        _canonical_json(payload)
        return payload

    def record(self, report: Mapping[str, Any]) -> dict[str, Any]:
        """Append an event; identical certification IDs are idempotent."""
        payload = self._normalize_report(report)
        payload_json = _canonical_json(payload)
        evidence_id = payload["certification_id"]
        with closing(self._connect()) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            existing = connection.execute(
                "SELECT sequence, event_hash, payload_json FROM certification_evidence "
                "WHERE evidence_id = ?",
                (evidence_id,),
            ).fetchone()
            if existing is not None:
                if existing["payload_json"] != payload_json:
                    raise ValueError("certification_id already exists with different evidence")
                return {
                    "status": "already_recorded",
                    "sequence": existing["sequence"],
                    "event_hash": existing["event_hash"],
                    "evidence_id": evidence_id,
                }
            latest = connection.execute(
                "SELECT sequence, event_hash FROM certification_evidence "
                "ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous_hash = latest["event_hash"] if latest else _GENESIS
            sequence = latest["sequence"] + 1 if latest else 1
            recorded_at = datetime.now(UTC).isoformat()
            event_hash = _event_hash(sequence, recorded_at, previous_hash, payload_json)
            connection.execute(
                "INSERT INTO certification_evidence "
                "(evidence_id, recorded_at, previous_hash, event_hash, payload_json) "
                "VALUES (?, ?, ?, ?, ?)",
                (evidence_id, recorded_at, previous_hash, event_hash, payload_json),
            )
            return {
                "status": "recorded",
                "sequence": sequence,
                "event_hash": event_hash,
                "evidence_id": evidence_id,
                "previous_hash": previous_hash,
            }

    def get_evidence(self, evidence_id: str) -> dict[str, Any] | None:
        """Return one immutable evidence payload by its exact certification ID."""
        if not isinstance(evidence_id, str) or not evidence_id.strip():
            raise ValueError("evidence_id must be a non-empty string")
        with closing(self._connect()) as connection, connection:
            row = connection.execute(
                "SELECT sequence, evidence_id, recorded_at, previous_hash, "
                "event_hash, payload_json FROM certification_evidence "
                "WHERE evidence_id = ?",
                (evidence_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "sequence": row["sequence"],
            "evidence_id": row["evidence_id"],
            "recorded_at": row["recorded_at"],
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            **json.loads(row["payload_json"]),
        }

    def verify_chain(self) -> dict[str, Any]:
        """Recompute every event hash and predecessor link."""
        with closing(self._connect()) as connection, connection:
            rows = connection.execute(
                "SELECT sequence, evidence_id, recorded_at, previous_hash, "
                "event_hash, payload_json "
                "FROM certification_evidence ORDER BY sequence"
            ).fetchall()
        expected_previous = _GENESIS
        verified = 0
        for row in rows:
            try:
                payload = json.loads(row["payload_json"])
                canonical = _canonical_json(payload)
                expected_hash = _event_hash(
                    row["sequence"], row["recorded_at"], row["previous_hash"], row["payload_json"]
                )
            except (TypeError, ValueError, json.JSONDecodeError):
                return {
                    "status": "mismatch",
                    "verified_records": verified,
                    "failed_sequence": row["sequence"],
                    "reason": "invalid_payload_encoding",
                }
            if (
                canonical != row["payload_json"]
                or row["previous_hash"] != expected_previous
                or row["event_hash"] != expected_hash
            ):
                return {
                    "status": "mismatch",
                    "verified_records": verified,
                    "failed_sequence": row["sequence"],
                    "reason": "hash_chain_integrity_mismatch",
                }
            expected_previous = row["event_hash"]
            verified += 1
        return {
            "status": "verified",
            "verified_records": verified,
            "latest_event_hash": expected_previous,
            "tamper_evident": True,
            "worm_storage": False,
        }

    def dashboard_snapshot(self, *, limit: int = 20) -> dict[str, Any]:
        """Return aggregate certification health and recent evidence."""
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 500:
            raise ValueError("limit must be an integer from 1 to 500")
        with closing(self._connect()) as connection, connection:
            totals = connection.execute(
                "SELECT COUNT(*) AS total, "
                "SUM(CASE WHEN json_extract(payload_json, '$.status') = "
                "'certified_for_research' THEN 1 ELSE 0 END) AS certified, "
                "SUM(CASE WHEN json_extract(payload_json, '$.status') = "
                "'blocked' THEN 1 ELSE 0 END) AS blocked "
                "FROM certification_evidence"
            ).fetchone()
            recent = connection.execute(
                "SELECT sequence, evidence_id, recorded_at, event_hash, payload_json "
                "FROM certification_evidence ORDER BY sequence DESC LIMIT ?",
                (limit,),
            ).fetchall()
        records = []
        for row in recent:
            payload = json.loads(row["payload_json"])
            records.append({
                "sequence": row["sequence"],
                "evidence_id": row["evidence_id"],
                "recorded_at": row["recorded_at"],
                "event_hash": row["event_hash"],
                **payload,
            })
        total = totals["total"] or 0
        certified = totals["certified"] or 0
        blocked = totals["blocked"] or 0
        return {
            "total_certifications": total,
            "certified_for_research": certified,
            "blocked": blocked,
            "certification_pass_rate": certified / total if total else None,
            "recent_evidence": records,
            "live_trading_enabled": False,
            "research_only": True,
        }


def build_source_diagnostics(result: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Project only observed per-source ingestion, storage and signature evidence."""
    if not isinstance(result, Mapping):
        raise ValueError("pipeline result must be a mapping")
    storage = result.get("storage_reports") or {}
    signatures = result.get("signature_reports") or {}
    issues = result.get("ingestion_issues") or result.get("signature_issues") or {}
    certification = result.get("certification")
    nested_certification = certification
    while (
        isinstance(nested_certification, Mapping)
        and isinstance(nested_certification.get("certification"), Mapping)
    ):
        nested_certification = nested_certification["certification"]
    source_reports = (
        nested_certification.get("source_reports")
        if isinstance(nested_certification, Mapping) else {}
    ) or {}
    reconciliation = (
        nested_certification.get("reconciliation")
        if isinstance(nested_certification, Mapping) else None
    )
    if not all(isinstance(value, Mapping) for value in (
        storage, signatures, issues, source_reports
    )):
        raise ValueError("pipeline evidence sections must be mappings")
    source_ids = set(storage) | set(signatures) | set(issues) | set(source_reports)
    missing_counts: dict[str, int] = {}
    conflict_counts: dict[str, int] = {}
    if isinstance(reconciliation, Mapping):
        for item in reconciliation.get("missing_records", []):
            for source_id in item.get("missing_sources", []):
                missing_counts[source_id] = missing_counts.get(source_id, 0) + 1
        for item in reconciliation.get("conflicts", []):
            for source_id in item.get("source_values", {}):
                conflict_counts[source_id] = conflict_counts.get(source_id, 0) + 1
    diagnostics: dict[str, dict[str, Any]] = {}
    for source_id in sorted(source_ids):
        if not isinstance(source_id, str) or not source_id:
            raise ValueError("source evidence keys must be non-empty strings")
        storage_report = storage.get(source_id)
        signature_report = signatures.get(source_id)
        issue = issues.get(source_id)
        storage_status = (
            storage_report.get("status")
            if isinstance(storage_report, Mapping) else "not_available"
        )
        signature_status = (
            signature_report.get("status")
            if isinstance(signature_report, Mapping) else "not_available"
        )
        source_report = source_reports.get(source_id)
        quality = (
            source_report.get("quality")
            if isinstance(source_report, Mapping) else None
        )
        session = (
            source_report.get("session_integrity")
            if isinstance(source_report, Mapping) else None
        )
        provenance = (
            source_report.get("provenance")
            if isinstance(source_report, Mapping) else None
        )
        quality_issues = quality.get("issues", []) if isinstance(quality, Mapping) else []
        session_issues = session.get("issues", []) if isinstance(session, Mapping) else []
        source_stage_status = (
            source_report.get("status")
            if isinstance(source_report, Mapping) else "not_available"
        )
        source_status = (
            "blocked" if issue or storage_status not in {"verified", "not_available"}
            or source_stage_status == "failed"
            else "verified" if signature_status == "verified"
            and source_stage_status == "passed"
            else "pending"
        )
        diagnostics[source_id] = {
            "status": source_status,
            "structural_quality_status": (
                quality.get("status") if isinstance(quality, Mapping) else "not_available"
            ),
            "structural_issue_count": (
                quality.get("issue_count") if isinstance(quality, Mapping) else None
            ),
            "structural_issue_counts_by_code": {
                code: sum(1 for item in quality_issues if item.get("code") == code)
                for code in sorted({item.get("code") for item in quality_issues})
                if code is not None
            },
            "session_integrity_status": (
                session.get("status") if isinstance(session, Mapping) else "not_available"
            ),
            "session_issue_count": (
                session.get("issue_count") if isinstance(session, Mapping) else None
            ),
            "session_issue_counts_by_code": {
                code: sum(1 for item in session_issues if item.get("code") == code)
                for code in sorted({item.get("code") for item in session_issues})
                if code is not None
            },
            "provenance_status": (
                provenance.get("status")
                if isinstance(provenance, Mapping) else "not_available"
            ),
            "missing_record_count": missing_counts.get(source_id, 0),
            "reconciliation_conflict_count": conflict_counts.get(source_id, 0),
            "storage_status": storage_status,
            "sha256": (
                storage_report.get("sha256")
                if isinstance(storage_report, Mapping) else None
            ),
            "byte_size": (
                storage_report.get("byte_size")
                if isinstance(storage_report, Mapping) else None
            ),
            "record_count": (
                storage_report.get("record_count")
                if isinstance(storage_report, Mapping) else None
            ),
            "lineage_id": (
                storage_report.get("lineage_id")
                if isinstance(storage_report, Mapping) else None
            ),
            "calendar_signature_status": signature_status,
            "calendar_signature": signature_report,
            "issue": issue,
        }
    return diagnostics


def record_ingestion_result(
    registry: CertificationEvidenceRegistry,
    result: Mapping[str, Any],
) -> dict[str, Any]:
    """Persist a pipeline outcome and return its dashboard evidence identifier.

    The ID is derived from the canonical pipeline result, making retries
    idempotent. No source is promoted to canonical and no quality metrics are
    inferred when the ingestion pipeline did not supply them.
    """
    if not isinstance(registry, CertificationEvidenceRegistry):
        raise ValueError("registry must be a CertificationEvidenceRegistry")
    if not isinstance(result, Mapping):
        raise ValueError("pipeline result must be a mapping")
    status = result.get("status")
    if status not in _ALLOWED_STATUSES:
        raise ValueError("pipeline result has an unsupported status")
    normalized_result = dict(result)
    result_digest = hashlib.sha256(
        _canonical_json(normalized_result).encode("utf-8")
    ).hexdigest()
    diagnostics = build_source_diagnostics(result)
    storage_reports = result.get("storage_reports") or {}
    signature_reports = result.get("signature_reports") or {}
    certification = result.get("certification")
    certification_chain = certification
    while (
        isinstance(certification_chain, Mapping)
        and isinstance(certification_chain.get("certification"), Mapping)
    ):
        certification_chain = certification_chain["certification"]
    source_digests = {
        source_id: item.get("sha256")
        for source_id, item in diagnostics.items()
    }
    dataset_sha256 = None
    if source_digests and all(
        isinstance(value, str)
        and len(value) == 64
        and all(char in "0123456789abcdef" for char in value)
        for value in source_digests.values()
    ):
        dataset_sha256 = hashlib.sha256(
            _canonical_json(source_digests).encode("utf-8")
        ).hexdigest()
    certification_payload = {
        "certification_id": f"ingestion-{result_digest}",
        "status": status,
        "reason": result.get("reason"),
        "source_count": len(diagnostics),
        "source_gate_count_passed": sum(
            item.get("status") == "verified" for item in diagnostics.values()
        ),
        "reconciliation_status": (
            certification.get("status")
            if isinstance(certification, Mapping) else "not_available"
        ),
        "authority_authenticated": result.get("authority_authenticated", False),
        "research_only": result.get("research_only") is True,
        "live_trading_enabled": result.get("live_trading_enabled"),
        "lineage": {
            source_id: item.get("lineage_id")
            for source_id, item in diagnostics.items()
            if item.get("lineage_id") is not None
        },
        "storage_reports": storage_reports,
        "signature_reports": signature_reports,
        "ingestion_issues": result.get("ingestion_issues") or {},
        "source_diagnostics": diagnostics,
        "dataset_sha256": dataset_sha256,
        "expires_at": result.get("expires_at"),
        "reconciliation_diagnostics": (
            certification_chain.get("reconciliation")
            if isinstance(certification_chain, Mapping) else None
        ),
    }
    return registry.record(certification_payload)
