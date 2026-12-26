"""Bounded HTTPX streaming adapter for explicitly authorized exchange downloads.

The default client is configured with TLS verification, no environment proxy
inheritance, no redirects, and bounded timeouts. DNS/IP egress policy remains
an infrastructure responsibility and is not claimed by this module.
"""
from __future__ import annotations

import httpx

from akhand_arth.authorized_download_contract import (
    DownloadPolicy,
    validate_download_response,
    validate_download_url,
)


def download_authorized_artifact(
    url: str,
    policy: DownloadPolicy,
    *,
    _transport: httpx.BaseTransport | None = None,
) -> tuple[bytes, dict[str, object]]:
    """Download one authorized artifact, enforcing the byte cap while streaming.

    `_transport` is a private dependency-injection seam for deterministic tests.
    Production callers must omit it so HTTPX uses its normal verified TLS stack.
    The configured host allowlist is exact; redirects and retries are disabled.
    """
    validate_download_url(url, policy)
    timeout = httpx.Timeout(policy.timeout_seconds)
    client_options: dict[str, object] = {
        "verify": True,
        "trust_env": False,
        "follow_redirects": False,
        "timeout": timeout,
    }
    if _transport is not None:
        client_options["transport"] = _transport

    chunks: list[bytes] = []
    total = 0
    try:
        with httpx.Client(**client_options) as client:
            with client.stream(
                "GET",
                url,
                headers={"Accept-Encoding": "identity"},
            ) as response:
                if str(response.url) != str(httpx.URL(url)):
                    raise ValueError("response URL differs from requested URL")
                if response.status_code != 200:
                    raise ValueError("download response status must be 200")
                content_encoding = response.headers.get("content-encoding", "identity")
                if content_encoding.lower() != "identity":
                    raise ValueError("compressed response bodies are not accepted")
                content_length = response.headers.get("content-length")
                if content_length is not None:
                    try:
                        declared_size = int(content_length)
                    except ValueError as exc:
                        raise ValueError("invalid Content-Length header") from exc
                    if declared_size < 0 or declared_size > policy.max_bytes:
                        raise ValueError("declared response size exceeds configured maximum")

                for chunk in response.iter_bytes():
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > policy.max_bytes:
                        raise ValueError("response exceeds configured maximum size")
                    chunks.append(chunk)

                body = b"".join(chunks)
                metadata = validate_download_response(
                    requested_url=url,
                    final_url=url,
                    status_code=response.status_code,
                    headers=response.headers,
                    body=body,
                    tls_verified=True,
                    policy=policy,
                )
                metadata["tls_verified_reported_by_transport"] = _transport is None\n                metadata["test_transport_injected"] = _transport is not None\n                metadata["transport"] = "httpx"
                metadata["environment_proxies_disabled"] = True
                metadata["streaming_byte_limit_enforced"] = True
                metadata["timeout_seconds"] = policy.timeout_seconds
                return body, metadata
    except httpx.HTTPError as exc:
        raise RuntimeError("authorized exchange download failed") from exc
