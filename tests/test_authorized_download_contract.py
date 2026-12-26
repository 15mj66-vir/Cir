from __future__ import annotations

import hashlib

import pytest

from akhand_arth.authorized_download_contract import (
    DownloadPolicy,
    validate_download_response,
    validate_download_url,
)


def _policy(**overrides) -> DownloadPolicy:
    values = {
        "allowed_hosts": ("archives.nseindia.com", "www.mcxindia.com"),
        "allowed_content_types": ("text/csv", "application/pdf"),
        "max_bytes": 1024,
        "timeout_seconds": 5,
    }
    values.update(overrides)
    return DownloadPolicy(**values)


def test_allowlisted_https_url_passes() -> None:
    result = validate_download_url(
        "https://archives.nseindia.com/path/file.csv", _policy(),
    )
    assert result == {
        "scheme": "https", "host": "archives.nseindia.com", "path": "/path/file.csv",
    }


@pytest.mark.parametrize(
    "url",
    [
        "http://archives.nseindia.com/file.csv",
        "https://evil.example/file.csv",
        "https://user:pass@archives.nseindia.com/file.csv",
        "https://archives.nseindia.com:8443/file.csv",
        "https://archives.nseindia.com/file.csv#fragment",
        "",
    ],
)
def test_unsafe_url_rejected(url: str) -> None:
    with pytest.raises(ValueError):
        validate_download_url(url, _policy())


def test_policy_rejects_redirects_and_invalid_limits() -> None:
    with pytest.raises(ValueError, match="redirects must be disabled"):
        _policy(max_redirects=1)
    with pytest.raises(ValueError, match="max_bytes"):
        _policy(max_bytes=0)
    with pytest.raises(ValueError, match="timeout_seconds"):
        _policy(timeout_seconds=0)
    with pytest.raises(ValueError, match="lowercase"):
        _policy(allowed_hosts=("Archives.NSEIndia.com",))


def _validate(**overrides):
    body = b"timestamp,open\\n2026-01-01,100\\n"
    args = {
        "requested_url": "https://archives.nseindia.com/data.csv",
        "final_url": "https://archives.nseindia.com/data.csv",
        "status_code": 200,
        "headers": {
            "Content-Type": "text/csv; charset=utf-8",
            "Content-Length": str(len(body)),
            "ETag": '"abc123"',
            "Last-Modified": "Sat, 26 Dec 2026 00:00:00 GMT",
        },
        "body": body,
        "tls_verified": True,
        "policy": _policy(),
    }
    args.update(overrides)
    return validate_download_response(**args), body


def test_valid_response_returns_hash_and_provenance_metadata() -> None:
    result, body = _validate()
    assert result["sha256"] == hashlib.sha256(body).hexdigest()
    assert result["byte_size"] == len(body)
    assert result["etag"] == '"abc123"'
    assert result["content_type"] == "text/csv"
    assert result["research_only"] is True


@pytest.mark.parametrize(
    "overrides, message",
    [
        ({"status_code": 206}, "status must be 200"),
        ({"tls_verified": False}, "TLS verification"),
        ({"final_url": "https://www.mcxindia.com/data.csv"}, "redirects or URL rewriting"),
        ({"body": "not-bytes"}, "body must be bytes"),
        ({"headers": {"Content-Type": "application/json"}}, "content type"),
        (
            {"headers": {"Content-Type": "text/csv", "Content-Length": "x"}},
            "invalid Content-Length",
        ),
        ({"headers": {"Content-Type": "text/csv", "Content-Length": "3"}}, "does not match"),
        ({"headers": {"Content-Type": "text/csv", "Content-Length": "2048"}}, "maximum"),
        ({"body": b"x" * 1025}, "maximum size"),
    ],
)
def test_invalid_response_fails_closed(overrides, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        _validate(**overrides)


def test_missing_content_length_is_allowed_and_optional_metadata_is_none() -> None:
    result, _ = _validate(headers={"Content-Type": "text/csv"})
    assert result["etag"] is None
    assert result["last_modified"] is None
