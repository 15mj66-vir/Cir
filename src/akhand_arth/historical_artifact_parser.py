"""Parse canonical OHLCV CSV bytes and bind rows to their source artifact."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
from collections.abc import Mapping
from datetime import datetime
from typing import Any

from akhand_arth.historical_source_provenance import verify_historical_source_manifest

PARSER_VERSION = "1.0.0"
CANONICAL_COLUMNS = (
    "timestamp", "session_id", "is_complete",
    "open", "high", "low", "close", "volume",
)


def parse_and_bind_canonical_ohlcv_csv(
    artifact: bytes,
    manifest: Mapping[str, Any],
) -> dict[str, Any]:
    """Verify exact artifact bytes, parse canonical CSV, and bind parsed rows.

    The CSV header and column order are fixed. Every record must belong to the
    manifest's single session. No vendor-specific inference or repair occurs.
    """
    provenance = verify_historical_source_manifest(artifact, manifest)
    if not provenance["is_valid"]:
        raise ValueError("artifact bytes do not match the supplied manifest")
    try:
        decoded = artifact.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError("artifact must be strict UTF-8") from exc
    if not decoded:
        raise ValueError("artifact is empty")

    stream = io.StringIO(decoded, newline="")
    try:
        reader = csv.reader(stream, strict=True)
        header = next(reader, None)
        if header is None:
            raise ValueError("CSV header is missing")
        if len(header) != len(set(header)):
            raise ValueError("CSV header contains duplicate columns")
        if tuple(header) != CANONICAL_COLUMNS:
            raise ValueError("CSV header does not match canonical column order")

        bars: list[dict[str, Any]] = []
        for row_number, values in enumerate(reader, start=2):
            if not values or (len(values) == 1 and not values[0].strip()):
                raise ValueError(f"blank CSV row at line {row_number}")
            if len(values) != len(CANONICAL_COLUMNS):
                raise ValueError(f"wrong column count at line {row_number}")
            record = dict(zip(CANONICAL_COLUMNS, values, strict=True))
            timestamp = record["timestamp"]
            try:
                parsed_timestamp = datetime.fromisoformat(
                    timestamp.replace("Z", "+00:00")
                )
            except ValueError as exc:
                raise ValueError(f"invalid timestamp at line {row_number}") from exc
            if parsed_timestamp.tzinfo is None or parsed_timestamp.utcoffset() is None:
                raise ValueError(f"timestamp must include timezone at line {row_number}")
            if not record["session_id"].strip():
                raise ValueError(f"session_id is empty at line {row_number}")
            if record["session_id"] != manifest["session_id"]:
                raise ValueError(f"session_id differs from manifest at line {row_number}")
            complete_text = record["is_complete"]
            if complete_text not in ("true", "false"):
                raise ValueError(f"is_complete must be true or false at line {row_number}")
            numeric: dict[str, float] = {}
            for field in ("open", "high", "low", "close", "volume"):
                try:
                    number = float(record[field])
                except ValueError as exc:
                    raise ValueError(f"invalid {field} at line {row_number}") from exc
                if not math.isfinite(number):
                    raise ValueError(f"non-finite {field} at line {row_number}")
                if number < 0:
                    raise ValueError(f"negative {field} at line {row_number}")
                numeric[field] = number
            if not numeric["volume"].is_integer():
                raise ValueError(f"volume must be an integer at line {row_number}")
            bars.append({
                "timestamp": timestamp,
                "session_id": record["session_id"],
                "is_complete": complete_text == "true",
                "open": numeric["open"],
                "high": numeric["high"],
                "low": numeric["low"],
                "close": numeric["close"],
                "volume": int(numeric["volume"]),
            })
    except StopIteration as exc:
        raise ValueError("CSV header is missing") from exc
    except csv.Error as exc:
        raise ValueError("malformed CSV") from exc

    if len(bars) != manifest["record_count"]:
        raise ValueError("parsed record count differs from manifest")
    lineage_payload = {
        "artifact_sha256": provenance["actual_sha256"],
        "parser_version": PARSER_VERSION,
        "schema_version": manifest["schema_version"],
        "columns": CANONICAL_COLUMNS,
        "bars": bars,
    }
    lineage_id = hashlib.sha256(
        json.dumps(
            lineage_payload, sort_keys=True, separators=(",", ":"), allow_nan=False
        ).encode("utf-8")
    ).hexdigest()
    return {
        "status": "parsed_and_bound",
        "bars": bars,
        "artifact_sha256": provenance["actual_sha256"],
        "provenance_id": provenance["provenance_id"],
        "parser_version": PARSER_VERSION,
        "schema_version": manifest["schema_version"],
        "lineage_id": lineage_id,
        "record_count": len(bars),
        "provider_authenticated": False,
        "research_only": True,
        "live_trading_enabled": False,
    }
