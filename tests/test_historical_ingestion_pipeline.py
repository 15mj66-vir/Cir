from __future__ import annotations

import base64
from typing import Any

import httpx
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from akhand_arth.authorized_download_contract import DownloadPolicy
from akhand_arth.calendar_signature_verification import canonical_calendar_bytes
from akhand_arth.historical_ingestion_pipeline import run_historical_ingestion_pipeline

ARTIFACT = (
    b"timestamp,session_id,is_complete,open,high,low,close,volume\n"
    b"2026-01-05T09:15:00+05:30,S1,true,99.5,101,99,100,1000\n"
)


def _signed_calendar(private_key: Ed25519PrivateKey) -> tuple[dict[str, Any], str]:
    calendar = {
        "calendar_id": "TEST-EQ-2026",
        "schema_version": "1",
        "provider": "Test Exchange",
        "publication_id": "PUB-001",
        "exchange": "TEST",
        "segment": "EQ",
        "timezone": "Asia/Kolkata",
        "retrieved_at": "2026-01-05T10:00:00+05:30",
        "effective_from": "2026-01-01",
        "effective_to": "2026-01-31",
        "holidays": [],
        "sessions": [{
            "session_id": "S1",
            "session_date": "2026-01-05",
            "open": "2026-01-05T09:15:00+05:30",
            "close": "2026-01-05T15:30:00+05:30",
            "breaks": [],
        }],
    }
    signature = base64.b64encode(
        private_key.sign(canonical_calendar_bytes(calendar))
    ).decode("ascii")
    return calendar, signature


def _trusted_keys(private_key: Ed25519PrivateKey) -> dict[str, dict[str, Any]]:
    public_key = private_key.public_key().public_bytes(
        encoding=serialization.Encoding.Raw,
        format=serialization.PublicFormat.Raw,
    )
    return {
        "test-key": {
            "algorithm": "Ed25519",
            "public_key_b64": base64.b64encode(public_key).decode("ascii"),
            "publisher": "Test Exchange",
            "valid_from": "2025-01-01T00:00:00+00:00",
            "valid_to": "2027-01-01T00:00:00+00:00",
            "revoked": False,
            "trust_status": "pinned",
        }
    }


def _source(calendar: dict[str, Any], signature: str) -> dict[str, Any]:
    return {
        "url": "https://archives.nseindia.com/sample.csv",
        "policy": DownloadPolicy(
            allowed_hosts=("archives.nseindia.com",),
            allowed_content_types=("text/csv",),
            max_bytes=4096,
            timeout_seconds=2,
        ),
        "manifest_fields": {
            "provider": "Test Vendor",
            "instrument_id": "TEST",
            "timeframe": "1m",
            "session_id": "S1",
            "schema_version": "1",
            "retrieved_at": "2026-01-05T10:00:00+05:30",
        },
        "calendar": calendar,
        "calendar_signature": signature,
        "calendar_key_id": "test-key",
        "expected_publisher": "Test Exchange",
        "bar_interval_seconds": 60,
        "expected_interval_seconds": 60,
    }


def _transport() -> httpx.MockTransport:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/csv", "content-length": str(len(ARTIFACT))},
            stream=httpx.ByteStream(ARTIFACT),
            request=request,
        )
    return httpx.MockTransport(handler)


def test_two_source_ingestion_storage_and_signed_certification_pass(tmp_path) -> None:
    private_key = Ed25519PrivateKey.generate()
    calendar, signature = _signed_calendar(private_key)
    source = _source(calendar, signature)
    result = run_historical_ingestion_pipeline(
        {"source_a": source, "source_b": source},
        artifact_root=tmp_path / "raw",
        trusted_keys=_trusted_keys(private_key),
        transports={"source_a": _transport(), "source_b": _transport()},
    )
    assert result["status"] == "certified_for_research"
    assert result["certification"]["status"] == "certified_for_research"
    assert result["canonical_source_selected"] is None
    assert result["live_trading_enabled"] is False
    assert result["broker_orders_enabled"] is False
    assert result["storage_reports"]["source_a"]["status"] == "verified"


def test_bad_calendar_signature_blocks_after_storage(tmp_path) -> None:
    private_key = Ed25519PrivateKey.generate()
    calendar, signature = _signed_calendar(private_key)
    calendar["publication_id"] = "TAMPERED"
    source = _source(calendar, signature)
    result = run_historical_ingestion_pipeline(
        {"source_a": source, "source_b": source},
        artifact_root=tmp_path / "raw",
        trusted_keys=_trusted_keys(private_key),
        transports={"source_a": _transport(), "source_b": _transport()},
    )
    assert result["status"] == "blocked"
    assert result["reason"] == "calendar_signature_gate_failed"
    assert result["certification"] is None
    assert result["authority_authenticated"] is False
    assert result["live_trading_enabled"] is False


def test_missing_policy_fails_before_download(tmp_path) -> None:
    private_key = Ed25519PrivateKey.generate()
    calendar, signature = _signed_calendar(private_key)
    source = _source(calendar, signature)
    del source["policy"]
    result = run_historical_ingestion_pipeline(
        {"source_a": source, "source_b": source},
        artifact_root=tmp_path / "raw",
        trusted_keys=_trusted_keys(private_key),
        transports={"source_a": _transport(), "source_b": _transport()},
    )
    assert result["status"] == "blocked"
    assert "source_a" in result["ingestion_issues"]
    assert result["certification"] is None


def test_empty_trust_registry_rejected(tmp_path) -> None:
    try:
        run_historical_ingestion_pipeline(
            {"source_a": {}, "source_b": {}},
            artifact_root=tmp_path / "raw",
            trusted_keys={},
        )
    except ValueError as exc:
        assert "trusted calendar key registry" in str(exc)
    else:
        raise AssertionError("empty trusted key registry must be rejected")


def test_whitespace_padded_source_identifier_rejected_before_download(tmp_path) -> None:
    private_key = Ed25519PrivateKey.generate()
    calendar, signature = _signed_calendar(private_key)
    source = _source(calendar, signature)

    try:
        run_historical_ingestion_pipeline(
            {" source_a": source, "source_b": source},
            artifact_root=tmp_path / "raw",
            trusted_keys=_trusted_keys(private_key),
            transports={" source_a": _transport(), "source_b": _transport()},
        )
    except ValueError as exc:
        assert "leading or trailing whitespace" in str(exc)
    else:
        raise AssertionError("ambiguous source identifier must be rejected")
