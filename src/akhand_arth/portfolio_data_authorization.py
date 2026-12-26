"""Fail-closed authorization gate for research portfolio data.

This module validates a caller-supplied, normalized certification envelope. It
never fetches market data, places orders, or enables live trading.
"""
from __future__ import annotations

import hashlib
import json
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
            if report.get("calendar_signature_status") != "verified":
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
