from __future__ import annotations

import hashlib

import pytest

from akhand_arth.historical_artifact_parser import (
    CANONICAL_COLUMNS,
    parse_and_bind_canonical_ohlcv_csv,
)


def _artifact(
    rows: str = "2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\\n",
) -> tuple[bytes, dict[str, object]]:
    data = (",".join(CANONICAL_COLUMNS) + "\\n" + rows).encode("utf-8")
    return data, {
        "provider": "fixture",
        "instrument_id": "TEST",
        "timeframe": "1m",
        "session_id": "S1",
        "schema_version": "1",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "record_count": rows.count("\\n"),
        "byte_size": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
    }


def test_valid_csv_is_parsed_and_bound_to_exact_bytes() -> None:
    data, manifest = _artifact()
    result = parse_and_bind_canonical_ohlcv_csv(data, manifest)
    assert result["status"] == "parsed_and_bound"
    assert result["bars"][0]["close"] == 100.0
    assert result["bars"][0]["volume"] == 1000
    assert result["artifact_sha256"] == hashlib.sha256(data).hexdigest()
    assert result["lineage_id"]


def test_lineage_id_is_deterministic() -> None:
    data, manifest = _artifact()
    first = parse_and_bind_canonical_ohlcv_csv(data, manifest)
    second = parse_and_bind_canonical_ohlcv_csv(data, manifest)
    assert first["lineage_id"] == second["lineage_id"]


@pytest.mark.parametrize("data", [b"\\xff", b""])
def test_invalid_utf8_or_empty_artifact_is_rejected(data: bytes) -> None:
    _, manifest = _artifact()
    manifest["byte_size"] = len(data)
    manifest["sha256"] = hashlib.sha256(data).hexdigest()
    manifest["record_count"] = 0
    with pytest.raises(ValueError):
        parse_and_bind_canonical_ohlcv_csv(data, manifest)


def test_duplicate_or_wrong_headers_are_rejected() -> None:
    for header in (
        b"timestamp,timestamp,is_complete,open,high,low,close,volume\\n",
        b"timestamp,session_id,is_complete,open,high,low,close,extra\\n",
    ):
        data = header
        manifest = {
            "provider": "fixture", "instrument_id": "TEST", "timeframe": "1m",
            "session_id": "S1", "schema_version": "1",
            "retrieved_at": "2026-01-05T10:00:00+05:30",
            "record_count": 0, "byte_size": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }
        with pytest.raises(ValueError):
            parse_and_bind_canonical_ohlcv_csv(data, manifest)


@pytest.mark.parametrize("row", [
    "bad,S1,true,1,2,0,1,10\\n",
    "2026-01-05T09:15:00,S1,true,1,2,0,1,10\\n",
    "2026-01-05T09:15:00+05:30,S1,yes,1,2,0,1,10\\n",
    "2026-01-05T09:15:00+05:30,S1,true,NaN,2,0,1,10\\n",
    "2026-01-05T09:15:00+05:30,S1,true,1,2,0,1,10.5\\n",
    "2026-01-05T09:15:00+05:30,S2,true,1,2,0,1,10\\n",
    "2026-01-05T09:15:00+05:30,S1,true,1,2,0,1\\n",
])
def test_malformed_records_are_rejected(row: str) -> None:
    data, manifest = _artifact(row)
    with pytest.raises(ValueError):
        parse_and_bind_canonical_ohlcv_csv(data, manifest)


def test_record_count_mismatch_is_rejected() -> None:
    data, manifest = _artifact()
    manifest["record_count"] = 2
    with pytest.raises(ValueError, match="record count"):
        parse_and_bind_canonical_ohlcv_csv(data, manifest)


def test_manifest_digest_mismatch_is_rejected() -> None:
    data, manifest = _artifact()
    manifest["sha256"] = "0" * 64
    with pytest.raises(ValueError, match="do not match"):
        parse_and_bind_canonical_ohlcv_csv(data, manifest)


def test_blank_rows_are_rejected() -> None:
    data, manifest = _artifact("\\n")
    with pytest.raises(ValueError, match="blank"):
        parse_and_bind_canonical_ohlcv_csv(data, manifest)
