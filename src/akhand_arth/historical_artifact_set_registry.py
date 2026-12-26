"""Immutable, hash-chained sets of separately certified historical session artifacts.

A set references existing certification IDs; it never copies or upgrades their
claims. Every component is re-authorized and every artifact is re-read and parsed
before the set is returned for paper/research use.
"""
from __future__ import annotations

import hashlib
import json
import math
import sqlite3
from collections.abc import Mapping, Sequence
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_GENESIS = "0" * 64


def _canonical(value: Any) -> str:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
            allow_nan=False,
        )
    except (TypeError, ValueError) as exc:
        raise ValueError("artifact set metadata must be finite JSON data") from exc


def _hash_event(sequence: int, recorded_at: str, previous_hash: str, payload: str) -> str:
    return hashlib.sha256(_canonical({
        "sequence": sequence,
        "recorded_at": recorded_at,
        "previous_hash": previous_hash,
        "payload_json": payload,
    }).encode("utf-8")).hexdigest()


class HistoricalArtifactSetRegistry:
    """Append-only registry for multi-session sets of certified source artifacts."""

    def __init__(self, database_path: str | Path) -> None:
        self.database_path = Path(database_path)
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS artifact_sets (
                    sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                    set_id TEXT NOT NULL UNIQUE,
                    recorded_at TEXT NOT NULL,
                    previous_hash TEXT NOT NULL,
                    event_hash TEXT NOT NULL,
                    payload_json TEXT NOT NULL
                );
                CREATE TRIGGER IF NOT EXISTS artifact_sets_no_update
                BEFORE UPDATE ON artifact_sets
                BEGIN SELECT RAISE(ABORT, 'artifact set registry is append-only'); END;
                CREATE TRIGGER IF NOT EXISTS artifact_sets_no_delete
                BEFORE DELETE ON artifact_sets
                BEGIN SELECT RAISE(ABORT, 'artifact set registry is append-only'); END;
            """)

    def _connect(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.database_path, timeout=15)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA busy_timeout=15000")
        return db

    def record_set(
        self,
        evidence_registry: Any,
        *,
        set_id: str,
        component_evidence_ids: Sequence[str],
        expected_sessions: Mapping[str, Sequence[date]],
        expires_at: datetime,
    ) -> dict[str, Any]:
        """Record an immutable evidence-set manifest after verifying components."""
        from akhand_arth.certification_evidence_registry import CertificationEvidenceRegistry

        if not isinstance(evidence_registry, CertificationEvidenceRegistry):
            raise ValueError("a CertificationEvidenceRegistry is required")
        if evidence_registry.verify_chain().get("status") != "verified":
            raise ValueError("component certification evidence chain is not verified")
        if not isinstance(set_id, str) or not set_id.strip():
            raise ValueError("set_id must be a non-empty string")
        if (
            not isinstance(component_evidence_ids, Sequence)
            or isinstance(component_evidence_ids, (str, bytes))
            or len(component_evidence_ids) < 2
            or any(not isinstance(item, str) or not item.strip()
                   for item in component_evidence_ids)
            or len(set(component_evidence_ids)) != len(component_evidence_ids)
        ):
            raise ValueError("at least two unique component evidence IDs are required")
        if not isinstance(expires_at, datetime) or expires_at.tzinfo is None:
            raise ValueError("expires_at must be timezone-aware")
        if not isinstance(expected_sessions, Mapping) or not expected_sessions:
            raise ValueError("expected exchange sessions are required")
        normalized_sessions: dict[str, list[str]] = {}
        for symbol, sessions in expected_sessions.items():
            if not isinstance(symbol, str) or not symbol.strip():
                raise ValueError("expected session symbols must be non-empty strings")
            if not isinstance(sessions, Sequence) or isinstance(sessions, (str, bytes)):
                raise ValueError(f"expected sessions for {symbol} must be a sequence")
            if not sessions or any(not isinstance(day, date) for day in sessions):
                raise ValueError(f"expected sessions for {symbol} must contain dates")
            ordered = sorted(set(sessions))
            if len(ordered) != len(sessions):
                raise ValueError(f"expected sessions for {symbol} contain duplicates")
            normalized_sessions[symbol.upper()] = [day.isoformat() for day in ordered]

        component_digests: dict[str, str] = {}
        for evidence_id in component_evidence_ids:
            record = evidence_registry.get_evidence(evidence_id)
            if record is None or record.get("status") != "certified_for_research":
                raise ValueError(f"component evidence {evidence_id} is missing or not certified")
            digest = record.get("dataset_sha256")
            if not isinstance(digest, str) or len(digest) != 64:
                raise ValueError(f"component evidence {evidence_id} has no dataset digest")
            component_digests[evidence_id] = digest
        set_digest = hashlib.sha256(_canonical({
            "components": component_digests,
            "expected_sessions": normalized_sessions,
        }).encode("utf-8")).hexdigest()
        payload = {
            "set_id": set_id,
            "component_evidence_ids": list(component_evidence_ids),
            "component_dataset_sha256": component_digests,
            "expected_sessions": normalized_sessions,
            "dataset_set_sha256": set_digest,
            "expires_at": expires_at.astimezone(UTC).isoformat(),
            "research_only": True,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }
        payload_json = _canonical(payload)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            existing = db.execute(
                "SELECT sequence,event_hash,payload_json FROM artifact_sets WHERE set_id=?",
                (set_id,),
            ).fetchone()
            if existing:
                if existing["payload_json"] != payload_json:
                    raise ValueError("set_id already exists with different artifact set")
                return {
                    "status": "already_recorded",
                    "sequence": existing["sequence"],
                    "event_hash": existing["event_hash"],
                    "dataset_set_sha256": set_digest,
                }
            latest = db.execute(
                "SELECT sequence,event_hash FROM artifact_sets ORDER BY sequence DESC LIMIT 1"
            ).fetchone()
            previous = latest["event_hash"] if latest else _GENESIS
            sequence = latest["sequence"] + 1 if latest else 1
            recorded_at = datetime.now(UTC).isoformat()
            event_hash = _hash_event(sequence, recorded_at, previous, payload_json)
            db.execute(
                "INSERT INTO artifact_sets "
                "(set_id,recorded_at,previous_hash,event_hash,payload_json) "
                "VALUES (?,?,?,?,?)",
                (set_id, recorded_at, previous, event_hash, payload_json),
            )
        return {
            "status": "recorded",
            "sequence": sequence,
            "event_hash": event_hash,
            "dataset_set_sha256": set_digest,
            "component_count": len(component_evidence_ids),
        }

    def get_set(self, set_id: str) -> dict[str, Any] | None:
        if not isinstance(set_id, str) or not set_id.strip():
            raise ValueError("set_id must be a non-empty string")
        with self._connect() as db:
            row = db.execute(
                "SELECT sequence,recorded_at,previous_hash,event_hash,payload_json "
                "FROM artifact_sets WHERE set_id=?",
                (set_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "sequence": row["sequence"],
            "recorded_at": row["recorded_at"],
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            **json.loads(row["payload_json"]),
        }

    def verify_chain(self) -> dict[str, Any]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT sequence,set_id,recorded_at,previous_hash,event_hash,payload_json "
                "FROM artifact_sets ORDER BY sequence"
            ).fetchall()
        previous = _GENESIS
        for _verified, row in enumerate(rows):
            try:
                payload = json.loads(row["payload_json"])
                canonical = _canonical(payload)
                expected = _hash_event(
                    row["sequence"], row["recorded_at"],
                    row["previous_hash"], row["payload_json"],
                )
            except (TypeError, ValueError, json.JSONDecodeError):
                return {"status": "mismatch", "failed_sequence": row["sequence"]}
            if (
                canonical != row["payload_json"]
                or row["previous_hash"] != previous
                or row["event_hash"] != expected
            ):
                return {"status": "mismatch", "failed_sequence": row["sequence"]}
            previous = row["event_hash"]
        return {
            "status": "verified",
            "verified_sets": len(rows),
            "latest_event_hash": previous,
            "tamper_evident": True,
            "worm_storage": False,
        }


def load_verified_artifact_set(
    set_registry: HistoricalArtifactSetRegistry,
    evidence_registry: Any,
    *,
    artifact_root: str | Path,
    set_id: str,
    now: datetime,
) -> dict[str, Any]:
    """Re-authorize and load every artifact, then enforce complete session coverage."""
    from akhand_arth.portfolio_data_authorization import load_authorized_portfolio_artifacts

    def denied(reason: str) -> dict[str, Any]:
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": [reason],
            "sessions": {},
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }

    if not isinstance(now, datetime) or now.tzinfo is None or now.utcoffset() is None:
        return denied("artifact set authorization clock must be timezone-aware")
    if set_registry.verify_chain().get("status") != "verified":
        return denied("artifact set registry hash chain is not verified")
    record = set_registry.get_set(set_id)
    if record is None:
        return denied("artifact set ID was not found")
    try:
        expiry = datetime.fromisoformat(record["expires_at"].replace("Z", "+00:00"))
    except (KeyError, TypeError, ValueError):
        return denied("artifact set expiry is invalid")
    if expiry.tzinfo is None or expiry <= now.astimezone(UTC):
        return denied("artifact set has expired")
    if record.get("live_trading_enabled") is not False or record.get("research_only") is not True:
        return denied("artifact set is not explicitly research-only")
    components = record.get("component_evidence_ids")
    component_digests = record.get("component_dataset_sha256")
    if (
        not isinstance(components, list)
        or len(components) < 2
        or len(set(components)) != len(components)
        or not isinstance(component_digests, Mapping)
        or set(components) != set(component_digests)
    ):
        return denied("artifact set component manifest is malformed")
    expected_sessions = record.get("expected_sessions")
    if not isinstance(expected_sessions, Mapping) or not expected_sessions:
        return denied("artifact set expected session map is missing")
    try:
        normalized_expected = {
            symbol: sorted(set(days)) for symbol, days in expected_sessions.items()
        }
        if any(
            not isinstance(symbol, str)
            or not symbol
            or not days
            or len(days) != len(expected_sessions[symbol])
            or any(
                not isinstance(day, str)
                or date.fromisoformat(day).isoformat() != day
                for day in days
            )
            for symbol, days in normalized_expected.items()
        ):
            return denied("artifact set expected session calendar is malformed")
        expected_digest = hashlib.sha256(_canonical({
            "components": dict(component_digests),
            "expected_sessions": normalized_expected,
        }).encode("utf-8")).hexdigest()
    except (TypeError, ValueError):
        return denied("artifact set expected session calendar is malformed")
    if expected_digest != record.get("dataset_set_sha256"):
        return denied("artifact set aggregate digest does not match its manifest")

    sessions: dict[str, dict[str, Any]] = {}
    observed: dict[str, set[str]] = {symbol: set() for symbol in expected_sessions}
    for evidence_id in components:
        digest = component_digests.get(evidence_id)
        if not isinstance(digest, str):
            return denied(f"component digest is missing for {evidence_id}")
        loaded = load_authorized_portfolio_artifacts(
            evidence_registry,
            artifact_root=artifact_root,
            evidence_id=evidence_id,
            dataset_sha256=digest,
            now=now,
        )
        if not loaded.get("authorized"):
            return denied(f"component {evidence_id} authorization or artifact verification failed")
        session_payload: dict[str, Any] = {}
        for source_id, source in loaded["sources"].items():
            manifest = source["manifest"]
            try:
                symbol = str(manifest["portfolio_symbol"]).upper()
                zone = ZoneInfo(str(manifest["session_timezone"]))
                days = {
                    datetime.fromisoformat(bar["timestamp"].replace("Z", "+00:00"))
                    .astimezone(zone).date().isoformat()
                    for bar in source["bars"]
                }
            except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError):
                return denied(f"component {evidence_id} has invalid symbol/timezone provenance")
            if symbol not in expected_sessions or len(days) != 1:
                return denied(f"component {evidence_id} is not one symbol/one exchange session")
            day = next(iter(days))
            if day not in expected_sessions[symbol]:
                return denied(f"component {evidence_id} falls outside expected session calendar")
            if day in observed[symbol]:
                return denied(f"duplicate certified session for {symbol}: {day}")
            observed[symbol].add(day)
            session_payload.setdefault(day, {})[symbol] = {
                "source_id": source_id,
                "manifest": manifest,
                "bars": source["bars"],
                "artifact_sha256": source["artifact_sha256"],
                "lineage_id": source["lineage_id"],
            }
        for day, values in session_payload.items():
            sessions.setdefault(day, {}).update(values)

    for symbol, expected in expected_sessions.items():
        missing = sorted(set(expected) - observed[symbol])
        unexpected = sorted(observed[symbol] - set(expected))
        if missing or unexpected:
            return denied(
                f"{symbol} session coverage mismatch; missing={len(missing)}, "
                f"unexpected={len(unexpected)}"
            )
    if not sessions:
        return denied("artifact set contains no session artifacts")
    return {
        "authorized": True,
        "status": "verified_complete_session_set",
        "set_id": set_id,
        "dataset_set_sha256": record["dataset_set_sha256"],
        "sessions": sessions,
        "expected_sessions": expected_sessions,
        "execution_scope": "paper_or_research_only",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
    }


def run_verified_artifact_set_portfolio_research(
    set_registry: HistoricalArtifactSetRegistry,
    evidence_registry: Any,
    *,
    artifact_root: str | Path,
    set_id: str,
    now: datetime,
    minimum_return_observations: int = 60,
    max_weight: float = 0.50,
    allow_test_data: bool = False,
) -> dict[str, Any]:
    """Build aligned DailyBar history from a verified set and run paper-only analytics.

    Every source session must carry explicit currency, point-in-time FX,
    entitlement, adjustment, symbol and timezone provenance. Incomplete candles,
    duplicate timestamps, missing sessions and optimizer validation errors block
    the entire snapshot. This function never places broker orders.
    """
    from akhand_arth.portfolio import DailyBar, PortfolioEngineConfig
    from akhand_arth.portfolio.engine import run_daily_portfolio_research

    loaded = load_verified_artifact_set(
        set_registry,
        evidence_registry,
        artifact_root=artifact_root,
        set_id=set_id,
        now=now,
    )
    if not loaded.get("authorized"):
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": loaded.get("reasons", ["artifact set authorization failed"]),
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }
    if (
        isinstance(minimum_return_observations, bool)
        or not isinstance(minimum_return_observations, int)
        or minimum_return_observations < 2
    ):
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": ["minimum_return_observations must be an integer >= 2"],
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }

    expected_raw = loaded["expected_sessions"]
    try:
        expected_sessions = {
            symbol.upper(): tuple(date.fromisoformat(day) for day in days)
            for symbol, days in expected_raw.items()
        }
    except (AttributeError, TypeError, ValueError):
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": ["verified artifact set has malformed session dates"],
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }

    symbols = tuple(sorted(expected_sessions))
    if len(symbols) < 2:
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": ["at least two portfolio symbols are required"],
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }

    bars: list[DailyBar] = []
    for day_text, daily_sources in sorted(loaded["sessions"].items()):
        day = date.fromisoformat(day_text)
        for symbol, source in sorted(daily_sources.items()):
            manifest = source["manifest"]
            required = (
                "currency",
                "fx_to_inr",
                "fx_as_of",
                "entitlement_verified",
                "adjusted",
                "portfolio_symbol",
                "session_timezone",
            )
            if any(key not in manifest for key in required):
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [
                        f"{symbol} {day} manifest lacks required portfolio provenance"
                    ],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            currency = manifest["currency"]
            fx_to_inr = manifest["fx_to_inr"]
            if (
                str(manifest["portfolio_symbol"]).upper() != symbol
                or not isinstance(currency, str)
                or not currency.strip()
                or isinstance(fx_to_inr, bool)
                or not isinstance(fx_to_inr, (int, float))
                or not math.isfinite(fx_to_inr)
                or fx_to_inr <= 0
                or manifest["entitlement_verified"] is not True
                or manifest["adjusted"] is not True
            ):
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [f"{symbol} {day} has invalid portfolio provenance"],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            try:
                fx_as_of = date.fromisoformat(str(manifest["fx_as_of"]))
            except (TypeError, ValueError):
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [f"{symbol} {day} has invalid FX as-of date"],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            if fx_as_of > day or (day - fx_as_of).days > 5:
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [f"{symbol} {day} FX rate is future-dated or stale"],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            candles = source["bars"]
            if not candles or any(row.get("is_complete") is not True for row in candles):
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [f"{symbol} {day} contains incomplete candles"],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            try:
                stamps = [
                    datetime.fromisoformat(row["timestamp"].replace("Z", "+00:00"))
                    for row in candles
                ]
                if any(stamp.tzinfo is None or stamp.utcoffset() is None for stamp in stamps):
                    raise ValueError("timezone missing")
                if stamps != sorted(stamps) or len(stamps) != len(set(stamps)):
                    raise ValueError("candle timestamps are duplicated or out of order")
                zone = ZoneInfo(str(manifest["session_timezone"]))
                if any(stamp.astimezone(zone).date() != day for stamp in stamps):
                    raise ValueError("candle timestamp does not match its session date")
                bar = DailyBar(
                    session_date=day,
                    symbol=symbol,
                    open=float(candles[0]["open"]),
                    high=max(float(row["high"]) for row in candles),
                    low=min(float(row["low"]) for row in candles),
                    close=float(candles[-1]["close"]),
                    volume=float(sum(row["volume"] for row in candles)),
                    currency=currency.upper(),
                    fx_to_inr=float(fx_to_inr),
                    source=str(source["source_id"]),
                    entitlement_verified=True,
                    adjusted=True,
                )
            except (KeyError, TypeError, ValueError, ZoneInfoNotFoundError) as exc:
                return {
                    "authorized": False,
                    "status": "blocked",
                    "reasons": [f"{symbol} {day} daily bar construction failed: {exc}"],
                    "portfolio_snapshot": None,
                    "live_trading_enabled": False,
                    "broker_orders_enabled": False,
                }
            bars.append(bar)

    try:
        config = PortfolioEngineConfig(
            minimum_observations=minimum_return_observations,
            execution_mode="paper",
            approval_required=True,
        )
        snapshot = run_daily_portfolio_research(
            bars,
            symbols,
            config=config,
            max_weight=max_weight,
            allow_test_data=allow_test_data,
            expected_sessions=expected_sessions,
        )
    except (TypeError, ValueError) as exc:
        return {
            "authorized": False,
            "status": "blocked",
            "reasons": [f"portfolio validation or optimization blocked: {exc}"],
            "portfolio_snapshot": None,
            "live_trading_enabled": False,
            "broker_orders_enabled": False,
        }
    return {
        "authorized": True,
        "status": "research_snapshot_ready",
        "set_id": set_id,
        "dataset_set_sha256": loaded["dataset_set_sha256"],
        "portfolio_snapshot": snapshot,
        "execution_scope": "paper_or_research_only",
        "live_trading_enabled": False,
        "broker_orders_enabled": False,
        "trade_approval_required": True,
    }
