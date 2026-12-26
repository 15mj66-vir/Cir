"""Fail-closed contract for authorized exchange artifact downloads.

No HTTP client is implemented here. A separately approved transport must
enforce the policy while streaming bytes, then pass its observed response to
the validator below.
"""
from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True, slots=True)
class DownloadPolicy:
    allowed_hosts: tuple[str, ...]
    allowed_content_types: tuple[str, ...]
    max_bytes: int = 100_000_000
    timeout_seconds: float = 20.0
    max_redirects: int = 0
    require_https: bool = True

    def __post_init__(self) -> None:
        if not self.allowed_hosts or any(
            not isinstance(host, str) or not host.strip() or host != host.lower()
            for host in self.allowed_hosts
        ):
            raise ValueError("allowed_hosts must contain lowercase hostnames")
        if len(set(self.allowed_hosts)) != len(self.allowed_hosts):
            raise ValueError("allowed_hosts must be unique")
        if not self.allowed_content_types or any(
            not isinstance(value, str) or not value.strip()
            for value in self.allowed_content_types
        ):
            raise ValueError("allowed_content_types must be non-empty strings")
        if self.max_bytes <= 0:
            raise ValueError("max_bytes must be positive")
        if self.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        if self.max_redirects != 0:
            raise ValueError("redirects must be disabled for exchange downloads")


def validate_download_url(url: str, policy: DownloadPolicy) -> dict[str, str]:
    """Validate an exact HTTPS host allowlist before a transport is invoked."""
    if not isinstance(url, str) or not url.strip():
        raise ValueError("url must be a non-empty string")
    parsed = urlsplit(url)
    if policy.require_https and parsed.scheme.lower() != "https":
        raise ValueError("download URL must use HTTPS")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("URL credentials are forbidden")
    if parsed.fragment:
        raise ValueError("URL fragments are forbidden")
    if not parsed.hostname or parsed.hostname.lower() not in policy.allowed_hosts:
        raise ValueError("download host is not allowlisted")
    if parsed.port not in (None, 443):
        raise ValueError("non-standard HTTPS ports are forbidden")
    if not parsed.path.startswith("/"):
        raise ValueError("download URL must contain an absolute path")
    return {
        "scheme": parsed.scheme.lower(),
        "host": parsed.hostname.lower(),
        "path": parsed.path,
    }


def validate_download_response(
    *,
    requested_url: str,
    final_url: str,
    status_code: int,
    headers: Mapping[str, str],
    body: bytes,
    tls_verified: bool,
    policy: DownloadPolicy,
) -> dict[str, object]:
    """Validate a fully received response and return immutable artifact facts.

    The transport must enforce max_bytes during streaming, a hard timeout,
    TLS certificate/hostname verification, and zero redirects. This function
    checks the transport's reported facts but cannot prove those controls ran.
    """
    requested = validate_download_url(requested_url, policy)
    final = validate_download_url(final_url, policy)
    if requested_url != final_url:
        raise ValueError("redirects or URL rewriting are forbidden")
    if requested["host"] != final["host"]:
        raise ValueError("final response host differs from requested host")
    if status_code != 200:
        raise ValueError("download response status must be 200")
    if tls_verified is not True:
        raise ValueError("TLS verification must be enabled")
    if not isinstance(body, bytes):
        raise ValueError("response body must be bytes")
    if len(body) > policy.max_bytes:
        raise ValueError("response exceeds configured maximum size")

    normalized_headers = {
        str(key).lower(): str(value).strip()
        for key, value in headers.items()
    }
    content_type = normalized_headers.get("content-type", "").split(";", 1)[0].strip().lower()
    allowed_types = {value.lower() for value in policy.allowed_content_types}
    if content_type not in allowed_types:
        raise ValueError("response content type is not allowlisted")
    content_length = normalized_headers.get("content-length")
    if content_length is not None:
        try:
            declared_size = int(content_length)
        except ValueError as exc:
            raise ValueError("invalid Content-Length header") from exc
        if declared_size != len(body):
            raise ValueError("Content-Length does not match received body size")
        if declared_size > policy.max_bytes:
            raise ValueError("declared response size exceeds configured maximum")

    return {
        "requested_url": requested_url,
        "final_url": final_url,
        "status_code": status_code,
        "content_type": content_type,
        "byte_size": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "etag": normalized_headers.get("etag"),
        "last_modified": normalized_headers.get("last-modified"),
        "tls_verified_reported_by_transport": True,
        "redirects_allowed": False,
        "research_only": True,
    }
