"""Compose historical-data validation stages into a fail-closed gate."""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any

from akhand_arth.exchange_session_integrity import validate_exchange_sessions
from akhand_arth.historical_artifact_parser import parse_and_bind_canonical_ohlcv_csv
from akhand_arth.historical_bar_quality import validate_historical_bars
from akhand_arth.historical_data_reconciliation import reconcile_historical_sources
from akhand_arth.historical_source_provenance import verify_historical_source_manifest


def certify_historical_dataset(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Run quality, session, provenance and cross-source reconciliation gates.

    Each source entry requires bars, sessions, artifact, manifest and
    bar_interval_seconds. Optional expected_session_id and
    expected_interval_seconds tighten the structural bar checks. No source is
    selected as authoritative and no data is repaired.
    """
    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("at least two named sources are required")

    reports: dict[str, dict[str, Any]] = {}
    bars_by_source: dict[str, Sequence[Mapping[str, Any]]] = {}
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if not isinstance(source, Mapping):
            raise ValueError(f"source {source_id} must be a mapping")
        required = ("bars", "sessions", "artifact", "manifest", "bar_interval_seconds")
        missing = [field for field in required if field not in source]
        if missing:
            reports[source_id] = {
                "status": "blocked",
                "issues": [{"code": "MISSING_INPUT", "fields": missing}],
            }
            continue

        bars = source["bars"]
        sessions = source["sessions"]
        artifact = source["artifact"]
        manifest = source["manifest"]
        interval = source["bar_interval_seconds"]
        if isinstance(bars, (str, bytes)) or not isinstance(bars, Sequence):
            reports[source_id] = {
                "status": "blocked",
                "issues": [{"code": "INVALID_BARS_INPUT"}],
            }
            continue
        if isinstance(manifest, Mapping) and manifest.get("record_count") != len(bars):
            reports[source_id] = {
                "status": "blocked",
                "issues": [{
                    "code": "RECORD_COUNT_MISMATCH",
                    "manifest_record_count": manifest.get("record_count"),
                    "parsed_bar_count": len(bars),
                }],
            }
            continue

        quality = validate_historical_bars(
            bars,
            expected_session_id=source.get("expected_session_id"),
            expected_interval_seconds=source.get("expected_interval_seconds"),
        )
        try:
            session_report = validate_exchange_sessions(
                bars, sessions, bar_interval_seconds=interval
            )
        except (TypeError, ValueError) as exc:
            session_report = {
                "status": "failed",
                "is_valid": False,
                "issues": [{"code": "SESSION_VALIDATION_ERROR", "detail": str(exc)}],
            }
        try:
            provenance = verify_historical_source_manifest(artifact, manifest)
        except (TypeError, ValueError) as exc:
            provenance = {
                "status": "mismatch",
                "is_valid": False,
                "issues": [{"code": "PROVENANCE_VALIDATION_ERROR", "detail": str(exc)}],
            }
        stage_passed = (
            quality.get("is_valid") is True
            and session_report.get("is_valid") is True
            and provenance.get("is_valid") is True
        )
        reports[source_id] = {
            "status": "passed" if stage_passed else "failed",
            "quality": quality,
            "session_integrity": session_report,
            "provenance": provenance,
        }
        bars_by_source[source_id] = bars

    reconciliation: dict[str, Any] | None = None
    if len(bars_by_source) == len(sources):
        reconciliation = reconcile_historical_sources(
            bars_by_source, absolute_tolerance=absolute_tolerance
        )

    source_gates_passed = (
        len(reports) == len(sources)
        and all(report.get("status") == "passed" for report in reports.values())
    )
    reconciliation_passed = (
        reconciliation is not None and reconciliation.get("status") == "matched"
    )
    status = (
        "certified_for_research"
        if source_gates_passed and reconciliation_passed
        else "blocked"
    )
    summary = {
        "status": status,
        "source_count": len(sources),
        "source_gate_count_passed": sum(
            report.get("status") == "passed" for report in reports.values()
        ),
        "reconciliation_status": (
            reconciliation.get("status") if reconciliation else "not_run"
        ),
        "canonical_source_selected": None,
        "data_modified": False,
        "live_trading_enabled": False,
        "research_only": True,
    }
    identity = {
        "summary": summary,
        "source_reports": reports,
        "reconciliation_id": (
            reconciliation.get("reconciliation_id") if reconciliation else None
        ),
    }
    certification_id = hashlib.sha256(
        json.dumps(
            identity, sort_keys=True, separators=(",", ":"), default=str
        ).encode("utf-8")
    ).hexdigest()
    return {
        "certification_id": certification_id,
        **summary,
        "source_reports": reports,
        "reconciliation": reconciliation,
    }



def certify_historical_artifacts(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Parse source artifacts internally, then certify only those derived bars.

    Each source requires artifact, manifest, sessions and bar_interval_seconds.
    Caller-supplied independent bars are deliberately ignored/not accepted.
    """
    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("at least two named sources are required")

    parsed_sources: dict[str, dict[str, Any]] = {}
    lineage: dict[str, dict[str, Any]] = {}
    parse_issues: dict[str, str] = {}
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if not isinstance(source, Mapping):
            raise ValueError(f"source {source_id} must be a mapping")
        required = ("artifact", "manifest", "sessions", "bar_interval_seconds")
        missing = [field for field in required if field not in source]
        if missing:
            parse_issues[source_id] = "missing inputs: " + ", ".join(missing)
            continue
        try:
            parsed = parse_and_bind_canonical_ohlcv_csv(
                source["artifact"], source["manifest"]
            )
        except (TypeError, ValueError) as exc:
            parse_issues[source_id] = str(exc)
            continue
        lineage[source_id] = {
            "lineage_id": parsed["lineage_id"],
            "artifact_sha256": parsed["artifact_sha256"],
            "parser_version": parsed["parser_version"],
            "record_count": parsed["record_count"],
        }
        parsed_sources[source_id] = {
            "bars": parsed["bars"],
            "sessions": source["sessions"],
            "artifact": source["artifact"],
            "manifest": source["manifest"],
            "bar_interval_seconds": source["bar_interval_seconds"],
            "expected_session_id": source["manifest"]["session_id"],
            "expected_interval_seconds": source.get("expected_interval_seconds"),
        }

    if parse_issues:
        return {
            "status": "blocked",
            "reason": "artifact_parse_or_lineage_failed",
            "parse_issues": parse_issues,
            "lineage": lineage,
            "certification": None,
            "research_only": True,
            "live_trading_enabled": False,
        }

    certification = certify_historical_dataset(
        parsed_sources, absolute_tolerance=absolute_tolerance
    )
    return {
        "status": certification["status"],
        "reason": (
            "artifact_derived_records_certified"
            if certification["status"] == "certified_for_research"
            else "certification_gate_failed"
        ),
        "lineage": lineage,
        "certification": certification,
        "research_only": True,
        "live_trading_enabled": False,
    }



def certify_historical_artifacts_with_calendars(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Validate versioned calendars and certify only artifact-derived bars."""
    from akhand_arth.authoritative_calendar_adapter import (
        validate_versioned_exchange_calendar,
    )

    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("at least two named sources are required")
    prepared: dict[str, dict[str, Any]] = {}
    calendar_lineage: dict[str, dict[str, Any]] = {}
    calendar_issues: dict[str, str] = {}
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if not isinstance(source, Mapping):
            raise ValueError(f"source {source_id} must be a mapping")
        calendar = source.get("calendar")
        try:
            normalized = validate_versioned_exchange_calendar(calendar)
        except (TypeError, ValueError) as exc:
            calendar_issues[source_id] = str(exc)
            continue
        calendar_lineage[source_id] = {
            "calendar_id": normalized["calendar_id"],
            "calendar_sha256": normalized["calendar_sha256"],
            "schema_version": normalized["schema_version"],
            "exchange": normalized["exchange"],
            "segment": normalized["segment"],
        }
        prepared[source_id] = {
            **{key: value for key, value in source.items() if key != "calendar"},
            "sessions": normalized["sessions"],
        }

    if calendar_issues:
        return {
            "status": "blocked",
            "reason": "calendar_validation_failed",
            "calendar_issues": calendar_issues,
            "calendar_lineage": calendar_lineage,
            "certification": None,
            "authority_authenticated": False,
            "research_only": True,
            "live_trading_enabled": False,
        }

    certification = certify_historical_artifacts(
        prepared, absolute_tolerance=absolute_tolerance
    )
    identity = {
        "certification_id": certification.get("certification_id"),
        "calendar_lineage": calendar_lineage,
    }
    calendar_bound_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "status": certification["status"],
        "reason": certification["reason"],
        "certification_id": calendar_bound_id,
        "calendar_lineage": calendar_lineage,
        "certification": certification,
        "authority_authenticated": False,
        "research_only": True,
        "live_trading_enabled": False,
    }



def certify_historical_artifacts_with_signed_calendars(
    sources: Mapping[str, Mapping[str, Any]],
    *,
    trusted_keys: Mapping[str, Mapping[str, Any]],
    absolute_tolerance: float = 0.0,
) -> dict[str, Any]:
    """Require operator-pinned Ed25519 signatures before calendar certification."""
    from akhand_arth.calendar_signature_verification import (
        verify_calendar_ed25519_signature,
    )

    if not isinstance(sources, Mapping) or len(sources) < 2:
        raise ValueError("at least two named sources are required")
    prepared: dict[str, dict[str, Any]] = {}
    signature_reports: dict[str, dict[str, Any]] = {}
    signature_issues: dict[str, str] = {}
    for source_id, source in sources.items():
        if not isinstance(source_id, str) or not source_id.strip():
            raise ValueError("source identifiers must be non-empty strings")
        if not isinstance(source, Mapping):
            raise ValueError(f"source {source_id} must be a mapping")
        try:
            report = verify_calendar_ed25519_signature(
                source.get("calendar"),
                signature_b64=source.get("calendar_signature"),
                key_id=source.get("calendar_key_id"),
                trusted_keys=trusted_keys,
                expected_publisher=source.get("expected_publisher"),
            )
        except (TypeError, ValueError) as exc:
            signature_issues[source_id] = str(exc)
            continue
        signature_reports[source_id] = report
        prepared[source_id] = {
            **source,
            "calendar": source["calendar"],
        }

    if signature_issues:
        return {
            "status": "blocked",
            "reason": "calendar_signature_verification_failed",
            "signature_issues": signature_issues,
            "signature_reports": signature_reports,
            "certification": None,
            "authority_authenticated": False,
            "research_only": True,
            "live_trading_enabled": False,
        }

    certification = certify_historical_artifacts_with_calendars(
        prepared, absolute_tolerance=absolute_tolerance
    )
    identity = {
        "certification_id": certification.get("certification_id"),
        "signature_reports": signature_reports,
    }
    signed_id = hashlib.sha256(
        json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "status": certification["status"],
        "reason": certification["reason"],
        "certification_id": signed_id,
        "signature_reports": signature_reports,
        "certification": certification,
        "authority_authenticated": True,
        "trust_basis": "operator_pinned_ed25519_key_registry",
        "research_only": True,
        "live_trading_enabled": False,
    }
