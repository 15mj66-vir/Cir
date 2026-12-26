"""Orchestrate authorized historical downloads, immutable storage and certification.

Requires caller-supplied URLs, DownloadPolicy, provenance metadata, signed
exchange calendars and an operator-pinned Ed25519 trust registry.
"""
from __future__ import annotations

import csv
import hashlib
import io
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx

from akhand_arth.authorized_download_contract import DownloadPolicy
from akhand_arth.calendar_signature_verification import verify_calendar_ed25519_signature
from akhand_arth.historical_artifact_parser import parse_and_bind_canonical_ohlcv_csv
from akhand_arth.historical_data_certification import (
    certify_historical_artifacts_with_signed_calendars,
)
from akhand_arth.httpx_streaming_download import download_authorized_artifact
from akhand_arth.immutable_artifact_store import ImmutableArtifactStore

_REQUIRED_MANIFEST_FIELDS = (
    "provider", "instrument_id", "timeframe", "session_id",
    "schema_version", "retrieved_at",
)


def _count_csv_records(artifact: bytes) -> int:
    try:
        text = artifact.decode("utf-8", errors="strict")
        reader = csv.reader(io.StringIO(text, newline=""), strict=True)
        if next(reader, None) is None:
            raise ValueError("CSV header is missing")
        return sum(1 for _ in reader)
    except (UnicodeDecodeError, csv.Error, StopIteration) as exc:
        raise ValueError("artifact is not a readable UTF-8 CSV") from exc


def run_historical_ingestion_pipeline(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    artifact_root: str | Path,
    trusted_keys: Mapping[str, Mapping[str, Any]],
    transports: Mapping[str, httpx.BaseTransport] | None = None,
    absolute_tolerance: float = 0.0,
    certification_expires_at: datetime | None = None,
) -> dict[str, Any]:
    """Download, persist, verify, parse and signed-calendar certify 2+ sources.

    Each source requires url, policy, manifest_fields, calendar,
    calendar_signature, calendar_key_id, expected_publisher and
    bar_interval_seconds. The optional transports mapping is a test seam;
    production callers should omit it.
    """
    if certification_expires_at is not None and (
        not isinstance(certification_expires_at, datetime)
        or certification_expires_at.tzinfo is None
        or certification_expires_at.utcoffset() is None
    ):
        raise ValueError("certification_expires_at must be a timezone-aware datetime")
    expires_at = (
        certification_expires_at.isoformat()
        if certification_expires_at is not None else None
    )
    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("at least two named historical sources are required")
    if not isinstance(trusted_keys, Mapping) or not trusted_keys:
        raise ValueError("an operator-pinned trusted calendar key registry is required")

    artifact_root_path = Path(artifact_root)
    injected = transports or {}
    source_inputs: dict[str, dict[str, Any]] = {}
    storage_reports: dict[str, dict[str, Any]] = {}
    ingestion_issues: dict[str, str] = {}

    for source_id, config in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if source_id != source_id.strip():
            raise ValueError("source identifiers must not contain leading or trailing whitespace")
        if not isinstance(config, Mapping):
            ingestion_issues[source_id] = "source configuration must be a mapping"
            continue
        required = (
            "url", "policy", "manifest_fields", "calendar", "calendar_signature",
            "calendar_key_id", "expected_publisher", "bar_interval_seconds",
        )
        missing = [field for field in required if field not in config]
        if missing:
            ingestion_issues[source_id] = "missing fields: " + ", ".join(missing)
            continue
        if not isinstance(config["policy"], DownloadPolicy):
            ingestion_issues[source_id] = "policy must be a DownloadPolicy instance"
            continue
        manifest_fields = config["manifest_fields"]
        if not isinstance(manifest_fields, Mapping):
            ingestion_issues[source_id] = "manifest_fields must be a mapping"
            continue
        missing_manifest = [
            field for field in _REQUIRED_MANIFEST_FIELDS if not manifest_fields.get(field)
        ]
        if missing_manifest:
            ingestion_issues[source_id] = (
                "missing manifest fields: " + ", ".join(missing_manifest)
            )
            continue

        try:
            body, download_metadata = download_authorized_artifact(
                config["url"], config["policy"], _transport=injected.get(source_id)
            )
            manifest = {
                **dict(manifest_fields),
                "record_count": _count_csv_records(body),
                "byte_size": len(body),
                "sha256": hashlib.sha256(body).hexdigest(),
            }
            parsed = parse_and_bind_canonical_ohlcv_csv(body, manifest)
            source_namespace = hashlib.sha256(source_id.encode("utf-8")).hexdigest()[:16]
            store = ImmutableArtifactStore(artifact_root_path / source_namespace)
            stored = store.put(
                body,
                metadata={
                    "source_id": source_id,
                    "manifest": manifest,
                    "download": download_metadata,
                    "lineage_id": parsed["lineage_id"],
                },
            )
            verification = store.verify(stored["sha256"])
            if verification.get("status") != "verified":
                ingestion_issues[source_id] = "stored artifact failed integrity verification"
                continue
            stored_bytes = Path(stored["artifact_path"]).read_bytes()
            if stored_bytes != body:
                ingestion_issues[source_id] = "stored bytes differ from downloaded bytes"
                continue

            source_inputs[source_id] = {
                "artifact": stored_bytes,
                "manifest": manifest,
                "calendar": config["calendar"],
                "calendar_signature": config["calendar_signature"],
                "calendar_key_id": config["calendar_key_id"],
                "expected_publisher": config["expected_publisher"],
                "bar_interval_seconds": config["bar_interval_seconds"],
                "expected_interval_seconds": config.get("expected_interval_seconds"),
            }
            storage_reports[source_id] = {
                "status": "verified",
                "sha256": stored["sha256"],
                "byte_size": stored["byte_size"],
                "deduplicated": stored["deduplicated"],
                "lineage_id": parsed["lineage_id"],
                "record_count": parsed["record_count"],
                "provider_authenticated": False,
                "tls_verified_reported_by_transport": download_metadata[
                    "tls_verified_reported_by_transport"
                ],
                "test_transport_injected": download_metadata["test_transport_injected"],
            }
        except (OSError, RuntimeError, TypeError, ValueError, httpx.HTTPError) as exc:
            ingestion_issues[source_id] = f"{type(exc).__name__}: {exc}"

    if ingestion_issues or len(source_inputs) != len(sources):
        return {
            "status": "blocked",
            "reason": "ingestion_or_storage_gate_failed",
            "ingestion_issues": ingestion_issues,
            "storage_reports": storage_reports,
            "certification": None,
            "research_only": True,
            "live_trading_enabled": False,
            "expires_at": expires_at,
        }

    signature_reports: dict[str, Any] = {}
    for source_id, source in source_inputs.items():
        try:
            signature_reports[source_id] = verify_calendar_ed25519_signature(
                source["calendar"],
                signature_b64=source["calendar_signature"],
                key_id=source["calendar_key_id"],
                trusted_keys=trusted_keys,
                expected_publisher=source["expected_publisher"],
            )
        except (TypeError, ValueError) as exc:
            ingestion_issues[source_id] = f"calendar signature invalid: {exc}"

    if ingestion_issues:
        return {
            "status": "blocked",
            "reason": "calendar_signature_gate_failed",
            "ingestion_issues": ingestion_issues,
            "storage_reports": storage_reports,
            "signature_reports": signature_reports,
            "certification": None,
            "authority_authenticated": False,
            "research_only": True,
            "live_trading_enabled": False,
            "expires_at": expires_at,
        }

    certification = certify_historical_artifacts_with_signed_calendars(
        source_inputs,
        trusted_keys=trusted_keys,
        absolute_tolerance=absolute_tolerance,
    )
    passed = certification.get("status") == "certified_for_research"
    return {
        "status": "certified_for_research" if passed else "blocked",
        "reason": (
            "download_storage_lineage_calendar_and_reconciliation_gates_passed"
            if passed else "historical_certification_gate_failed"
        ),
        "storage_reports": storage_reports,
        "signature_reports": signature_reports,
        "certification": certification,
        "authority_authenticated": certification.get("authority_authenticated", False),
        "canonical_source_selected": None,
        "data_modified": False,
        "research_only": True,
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "expires_at": expires_at,
    }
