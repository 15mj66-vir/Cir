"""Fail-closed authorization gate for research portfolio data.

This module validates a caller-supplied, normalized certification envelope. It
never fetches market data, places orders, or enables live trading.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def authorize_portfolio_dataset(
    evidence: Mapping[str, Any],
    *,
    dataset_sha256: str,
    now: datetime,
    audit_chain_verified: bool,
) -> dict[str, Any]:
    """Return an explicit allow/deny decision for paper/research portfolio use.

    Required envelope fields are intentionally strict: certification status,
    identity, expiry, authority authentication, immutable dataset digest,
    source diagnostics and reconciliation diagnostics. Missing fields deny.
    """
    reasons: list[str] = []
    if not isinstance(evidence, Mapping):
        return _denied(["evidence must be a mapping"])

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return _denied(["authorization clock must be timezone-aware"])
    now_utc = now.astimezone(UTC)

    if evidence.get("status") != "certified_for_research":
        reasons.append("certification is not certified_for_research")
    if evidence.get("research_only") is not True:
        reasons.append("research_only must be true")
    if evidence.get("live_trading_enabled") is not False:
        reasons.append("live_trading_enabled must be false")
    if evidence.get("authority_authenticated") is not True:
        reasons.append("exchange authority is not authenticated")
    if audit_chain_verified is not True:
        reasons.append("certification evidence audit chain is not verified")

    certification_id = evidence.get("certification_id")
    if not isinstance(certification_id, str) or not certification_id.strip():
        reasons.append("certification_id is missing")
    supplied_digest = evidence.get("dataset_sha256")
    if (
        not isinstance(dataset_sha256, str)
        or _SHA256.fullmatch(dataset_sha256) is None
        or not isinstance(supplied_digest, str)
        or _SHA256.fullmatch(supplied_digest) is None
        or supplied_digest != dataset_sha256
    ):
        reasons.append("dataset SHA-256 does not match certified evidence")

    expires_at = evidence.get("expires_at")
    if not isinstance(expires_at, str):
        reasons.append("certification expiry is missing")
    else:
        try:
            expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
            if expiry.tzinfo is None or expiry.utcoffset() is None:
                raise ValueError("expiry must include a timezone")
            if expiry.astimezone(UTC) <= now_utc:
                reasons.append("certification has expired")
        except ValueError:
            reasons.append("certification expiry is invalid")

    sources = evidence.get("source_diagnostics")
    if not isinstance(sources, Mapping) or not sources:
        reasons.append("source diagnostics are missing")
    else:
        for source_id, report in sources.items():
            if (
                not isinstance(source_id, str)
                or not source_id.strip()
                or not isinstance(report, Mapping)
            ):
                reasons.append("source diagnostics contain an invalid entry")
                continue
            if report.get("status") != "verified":
                reasons.append(f"source {source_id} is not verified")
            if report.get("storage_status") != "verified":
                reasons.append(f"source {source_id} storage is not verified")
            signature_status = report.get(
                "calendar_signature_status", report.get("signature_status")
            )
            if signature_status != "verified":
                reasons.append(f"source {source_id} calendar signature is not verified")
            for key in ("missing_record_count", "reconciliation_conflict_count"):
                value = report.get(key)
                if isinstance(value, bool) or not isinstance(value, int) or value != 0:
                    reasons.append(f"source {source_id} {key} is not zero")

    reconciliation = evidence.get("reconciliation_diagnostics")
    if not isinstance(reconciliation, Mapping):
        reasons.append("reconciliation diagnostics are missing")
    else:
        if reconciliation.get("status") != "passed":
            reasons.append("multi-source reconciliation has not passed")
        for key in ("missing_record_count", "conflict_count"):
            value = reconciliation.get(key)
            if isinstance(value, bool) or not isinstance(value, int) or value != 0:
                reasons.append(f"reconciliation {key} is not zero")

    if reasons:
        return _denied(reasons)
    return {
        "authorized": True,
        "status": "authorized_for_research",
        "certification_id": certification_id,
        "dataset_sha256": dataset_sha256,
        "authorized_at": now_utc.isoformat(),
        "execution_scope": "paper_or_research_only",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "reasons": [],
    }


def _denied(reasons: list[str]) -> dict[str, Any]:
    return {
        "authorized": False,
        "status": "blocked",
        "execution_scope": "none",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "reasons": reasons,
    }


def authorize_registered_portfolio_dataset(
    registry: Any,
    *,
    evidence_id: str,
    dataset_sha256: str,
    now: datetime,
) -> dict[str, Any]:
    """Authorize only evidence retrieved from the append-only registry.

    The registry chain is verified before its exact evidence record is used.
    The artifact-set digest and expiry must already be persisted in that record;
    this adapter never accepts caller-invented certification fields.
    """
    from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry

    if not isinstance(registry, CertificationEvidenceRegistry):
        return _denied(["a CertificationEvidenceRegistry instance is required"])
    chain = registry.verify_chain()
    if chain.get("status") != "verified":
        return _denied(["certification evidence audit chain is not verified"])
    record = registry.get_evidence(evidence_id)
    if record is None:
        return _denied(["certification evidence ID was not found"])
    expires_at = record.get("expires_at")
    if not isinstance(expires_at, str):
        return _denied(["registered certification expiry is missing"])
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError:
        return _denied(["registered certification expiry is invalid"])
    if expiry.tzinfo is None or expiry.utcoffset() is None:
        return _denied(["registered certification expiry must include a timezone"])
    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return _denied(["authorization clock must be timezone-aware"])
    if expiry.astimezone(UTC) <= now.astimezone(UTC):
        return _denied(["registered certification has expired"])

    source_diagnostics = record.get("source_diagnostics")
    if not isinstance(source_diagnostics, Mapping) or not source_diagnostics:
        return _denied(["registered source diagnostics are missing"])
    source_digests: dict[str, str] = {}
    for source_id, source_report in source_diagnostics.items():
        if not isinstance(source_id, str) or not isinstance(source_report, Mapping):
            return _denied(["registered source diagnostics are malformed"])
        source_digest = source_report.get("sha256")
        if not isinstance(source_digest, str) or _SHA256.fullmatch(source_digest) is None:
            return _denied([f"source {source_id} has no valid immutable artifact digest"])
        source_digests[source_id] = source_digest
    calculated_dataset_digest = hashlib.sha256(
        json.dumps(
            source_digests, sort_keys=True, separators=(",", ":"), ensure_ascii=False
        ).encode("utf-8")
    ).hexdigest()
    if record.get("dataset_sha256") != calculated_dataset_digest:
        return _denied(["registered dataset digest does not match its source artifact digests"])

    raw_reconciliation = record.get("reconciliation_diagnostics")
    if isinstance(raw_reconciliation, Mapping):
        missing_records = raw_reconciliation.get("missing_records", [])
        conflicts = raw_reconciliation.get("conflicts", [])
        missing_count = len(missing_records) if isinstance(missing_records, list) else -1
        conflict_count = len(conflicts) if isinstance(conflicts, list) else -1
        reconciliation_status = (
            "passed"
            if raw_reconciliation.get("status") in {"matched", "passed"}
            and missing_count == 0
            and conflict_count == 0
            else "blocked"
        )
        normalized_reconciliation = {
            "status": reconciliation_status,
            "missing_record_count": missing_count,
            "conflict_count": conflict_count,
        }
    else:
        normalized_reconciliation = None
    envelope = {
        **record,
        "reconciliation_diagnostics": normalized_reconciliation,
    }
    return authorize_portfolio_dataset(
        envelope,
        dataset_sha256=dataset_sha256,
        now=now,
        audit_chain_verified=True,
    )


def load_authorized_portfolio_artifacts(
    registry: Any,
    *,
    artifact_root: str | Path,
    evidence_id: str,
    dataset_sha256: str,
    now: datetime,
) -> dict[str, Any]:
    """Load parsed rows only from artifacts covered by verified registry evidence.

    Source namespaces and artifact digests are derived from the registry record.
    Each artifact and its stored manifest are verified from the same byte snapshot
    before canonical parsing. No caller-supplied file paths or manifests are trusted.
    """
    from akhand_arth.historical_artifact_parser import parse_and_bind_canonical_ohlcv_csv
    from akhand_arth.immutable_artifact_store import ImmutableArtifactStore

    decision = authorize_registered_portfolio_dataset(
        registry,
        evidence_id=evidence_id,
        dataset_sha256=dataset_sha256,
        now=now,
    )
    if not decision.get("authorized"):
        return {
            "authorized": False,
            "status": "blocked",
            "decision": decision,
            "sources": {},
        }
    record = registry.get_evidence(evidence_id)
    if record is None:
        return _denied_loader("registered certification evidence disappeared")
    source_diagnostics = record.get("source_diagnostics")
    if not isinstance(source_diagnostics, Mapping) or not source_diagnostics:
        return _denied_loader("registered source diagnostics are missing")

    root = Path(artifact_root)
    loaded: dict[str, Any] = {}
    for source_id, diagnostic in sorted(source_diagnostics.items()):
        if not isinstance(diagnostic, Mapping):
            return _denied_loader(f"source {source_id} diagnostics are malformed")
        digest = diagnostic.get("sha256")
        if not isinstance(digest, str) or _SHA256.fullmatch(digest) is None:
            return _denied_loader(f"source {source_id} artifact digest is invalid")
        namespace = hashlib.sha256(source_id.encode("utf-8")).hexdigest()[:16]
        store = ImmutableArtifactStore(root / namespace)
        snapshot = store.read_verified(digest)
        if snapshot.get("status") != "verified":
            return _denied_loader(
                f"source {source_id} immutable artifact verification failed: "
                f"{snapshot.get('reason', snapshot.get('status'))}"
            )
        metadata = snapshot.get("metadata")
        if not isinstance(metadata, Mapping) or metadata.get("source_id") != source_id:
            return _denied_loader(f"source {source_id} artifact namespace binding failed")
        manifest = metadata.get("manifest")
        if not isinstance(manifest, Mapping):
            return _denied_loader(f"source {source_id} stored manifest is missing")
        try:
            parsed = parse_and_bind_canonical_ohlcv_csv(snapshot["artifact"], manifest)
        except (TypeError, ValueError) as exc:
            return _denied_loader(f"source {source_id} canonical parse failed: {exc}")
        if parsed.get("artifact_sha256") != digest:
            return _denied_loader(f"source {source_id} parsed digest differs from registry")
        if parsed.get("lineage_id") != diagnostic.get("lineage_id"):
            return _denied_loader(f"source {source_id} parsed lineage differs from registry")
        if not parsed.get("bars"):
            return _denied_loader(f"source {source_id} artifact contains no bars")
        loaded[source_id] = {
            "artifact_sha256": digest,
            "lineage_id": parsed["lineage_id"],
            "manifest": dict(manifest),
            "bars": parsed["bars"],
            "research_only": True,
            "live_trading_enabled": False,
        }

    return {
        "authorized": True,
        "status": "authorized_for_research",
        "certification_id": evidence_id,
        "dataset_sha256": dataset_sha256,
        "execution_scope": "paper_or_research_only",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "sources": loaded,
    }


def _denied_loader(reason: str) -> dict[str, Any]:
    return {
        "authorized": False,
        "status": "blocked",
        "execution_scope": "none",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "reasons": [reason],
        "sources": {},
    }


def run_authorized_daily_portfolio_research(
    registry: Any,
    *,
    artifact_root: str | Path,
    evidence_id: str,
    dataset_sha256: str,
    now: datetime,
    symbols: tuple[str, ...],
    expected_sessions: Mapping[str, list[Any] | tuple[Any, ...]],
    max_weight: float = 0.50,
    allow_test_data: bool = False,
) -> dict[str, Any]:
    """Authorize, construct DailyBar records and run the paper-only research engine.

    Instrument identity, currency, FX, entitlement and adjustment flags must be
    present in each stored signed-manifest payload. Duplicate instruments are
    rejected: independently reconciled vendor copies are not silently treated as
    separate portfolio assets or arbitrarily promoted to canonical data.
    """
    from datetime import date
    from datetime import datetime as DateTime
    from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

    from akhand_arth.portfolio import DailyBar, run_daily_portfolio_research

    loaded = load_authorized_portfolio_artifacts(
        registry,
        artifact_root=artifact_root,
        evidence_id=evidence_id,
        dataset_sha256=dataset_sha256,
        now=now,
    )
    if not loaded.get("authorized"):
        return {
            "authorized": False,
            "status": "blocked",
            "decision": loaded,
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }

    if not isinstance(symbols, tuple) or any(
        not isinstance(symbol, str) or not symbol.strip() for symbol in symbols
    ):
        return _denied_research("portfolio symbols must be a tuple of non-empty strings")
    selected = tuple(sorted(set(symbol.upper() for symbol in symbols)))
    if len(selected) < 2 or len(selected) != len(symbols):
        return _denied_research("at least two unique portfolio symbols are required")
    if not isinstance(expected_sessions, Mapping) or not expected_sessions:
        return _denied_research("a dated exchange session calendar is required")
    bars: list[Any] = []
    observed_symbols: set[str] = set()
    seen: set[tuple[date, str]] = set()
    for source_id, source in loaded["sources"].items():
        manifest = source["manifest"]
        required = (
            "portfolio_symbol", "session_timezone", "currency", "fx_to_inr", "fx_as_of"
        )
        missing = [key for key in required if key not in manifest]
        if missing:
            return _denied_research(
                f"source {source_id} manifest lacks portfolio fields: {', '.join(missing)}"
            )
        symbol = str(manifest["portfolio_symbol"]).strip().upper()
        if symbol not in selected:
            return _denied_research(
                f"source {source_id} instrument {symbol} is outside selected portfolio"
            )
        if symbol in observed_symbols:
            return _denied_research(
                f"multiple source artifacts map to {symbol}; canonical reconciled "
                "portfolio artifact is required"
            )
        observed_symbols.add(symbol)
        currency = manifest["currency"]
        fx_to_inr = manifest["fx_to_inr"]
        if (
            not isinstance(currency, str)
            or not currency.strip()
            or isinstance(fx_to_inr, bool)
            or not isinstance(fx_to_inr, (int, float))
            or not math.isfinite(fx_to_inr)
            or fx_to_inr <= 0
        ):
            return _denied_research(f"source {source_id} has invalid currency or FX metadata")
        try:
            fx_as_of = date.fromisoformat(str(manifest["fx_as_of"]))
        except (TypeError, ValueError):
            return _denied_research(f"source {source_id} has invalid FX as-of date")
        entitlement = manifest.get("entitlement_verified") is True
        adjusted = manifest.get("adjusted") is True
        if not entitlement or not adjusted:
            return _denied_research(
                f"source {source_id} lacks verified entitlement or corporate-action adjustment"
            )
        try:
            session_zone = ZoneInfo(str(manifest["session_timezone"]))
        except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError) as exc:
            return _denied_research(
                f"source {source_id} has invalid session timezone: {exc}"
            )
        grouped_rows: dict[date, list[tuple[DateTime, Mapping[str, Any]]]] = {}
        for row in source["bars"]:
            try:
                stamp = DateTime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                if stamp.tzinfo is None or stamp.utcoffset() is None:
                    raise ValueError("timezone missing")
                session_day = stamp.astimezone(session_zone).date()
                grouped_rows.setdefault(session_day, []).append((stamp, row))
            except (KeyError, TypeError, ValueError) as exc:
                return _denied_research(
                    f"source {source_id} has an invalid candle timestamp: {exc}"
                )
        for day, timed_rows in sorted(grouped_rows.items()):
            if fx_as_of > day or (day - fx_as_of).days > 5:
                return _denied_research(
                    f"source {source_id} FX metadata is future-dated or stale for {day}"
                )
            ordered_rows = sorted(timed_rows, key=lambda item: item[0])
            stamps = [item[0] for item in ordered_rows]
            if len(stamps) != len(set(stamps)):
                return _denied_research(f"source {source_id} has duplicate candle timestamps")
            sessions = {item[1].get("session_id") for item in ordered_rows}
            if len(sessions) != 1:
                return _denied_research(
                    f"source {source_id} has multiple session IDs within {day}"
                )
            rows = [item[1] for item in ordered_rows]
            try:
                bar = DailyBar(
                    session_date=day,
                    symbol=symbol,
                    close=rows[-1]["close"],
                    currency=currency.upper(),
                    fx_to_inr=float(fx_to_inr),
                    source=source_id,
                    entitlement_verified=entitlement,
                    adjusted=adjusted,
                    open=rows[0]["open"],
                    high=max(row["high"] for row in rows),
                    low=min(row["low"] for row in rows),
                    volume=float(sum(row["volume"] for row in rows)),
                )
            except (KeyError, TypeError, ValueError) as exc:
                return _denied_research(f"source {source_id} cannot form a daily bar: {exc}")
            key = (day, symbol)
            if key in seen:
                return _denied_research(f"duplicate daily bar detected: {day} {symbol}")
            seen.add(key)
            bars.append(bar)

    if observed_symbols != set(selected):
        missing_symbols = sorted(set(selected) - observed_symbols)
        return _denied_research(
            "certified artifacts do not cover every selected symbol: "
            + ", ".join(missing_symbols)
        )
    if any(
        not isinstance(day, date)
        for sessions in expected_sessions.values()
        for day in sessions
    ):
        return _denied_research("expected exchange sessions must contain date objects")
    try:
        snapshot = run_daily_portfolio_research(
            bars,
            selected,
            max_weight=max_weight,
            allow_test_data=allow_test_data,
            expected_sessions=expected_sessions,
        )
    except (TypeError, ValueError) as exc:
        return _denied_research(f"daily portfolio validation or optimization blocked: {exc}")
    return {
        "authorized": True,
        "status": "research_snapshot_ready",
        "certification_id": evidence_id,
        "dataset_sha256": dataset_sha256,
        "portfolio_snapshot": snapshot,
        "execution_scope": "paper_or_research_only",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "trade_approval_required": True,
    }


def _denied_research(reason: str) -> dict[str, Any]:
    return {
        "authorized": False,
        "status": "blocked",
        "execution_scope": "none",
        "reasons": [reason],
        "portfolio_snapshot": None,
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
    }
