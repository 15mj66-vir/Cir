from __future__ import annotations

import httpx
import pytest

from akhand_arth.authorized_download_contract import DownloadPolicy
from akhand_arth.httpx_streaming_download import download_authorized_artifact


def _policy(**overrides) -> DownloadPolicy:
    values = {
        "allowed_hosts": ("archives.nseindia.com",),
        "allowed_content_types": ("text/csv",),
        "max_bytes": 64,
        "timeout_seconds": 2,
    }
    values.update(overrides)
    return DownloadPolicy(**values)


def _response(
    request: httpx.Request,
    *,
    body: bytes = b"open,close\n100,101\n",
    status: int = 200,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    response_headers = {
        "content-type": "text/csv",
        "content-length": str(len(body)),
    }
    if headers:
        response_headers.update(headers)
    return httpx.Response(
        status,
        headers=response_headers,
        stream=httpx.ByteStream(body),
        request=request,
    )


def test_streaming_download_returns_body_and_digest_metadata() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert request.headers["accept-encoding"] == "identity"
        return _response(request)

    body, metadata = download_authorized_artifact(
        "https://archives.nseindia.com/daily.csv",
        _policy(),
        _transport=httpx.MockTransport(handler),
    )
    assert body == b"open,close\n100,101\n"
    assert metadata["byte_size"] == len(body)
    assert metadata["sha256"]
    assert metadata["streaming_byte_limit_enforced"] is True
    assert metadata["environment_proxies_disabled"] is True
    assert metadata["tls_verified_reported_by_transport"] is False
    assert metadata["test_transport_injected"] is True


def test_oversized_declared_response_rejected_before_body_read() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(request, body=b"x", headers={"content-length": "999"})

    with pytest.raises(ValueError, match="declared response size"):
        download_authorized_artifact(
            "https://archives.nseindia.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )


class _ChunkStream(httpx.SyncByteStream):
    def __iter__(self):
        yield b"x" * 40
        yield b"y" * 40

    def close(self) -> None:
        return None


def test_oversized_stream_rejected_even_without_content_length() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            headers={"content-type": "text/csv"},
            stream=_ChunkStream(),
            request=request,
        )

    with pytest.raises(ValueError, match="maximum size"):
        download_authorized_artifact(
            "https://archives.nseindia.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )


@pytest.mark.parametrize("status", [301, 302, 307, 308, 404, 500])
def test_non_200_response_fails_closed(status: int) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(request, status=status)

    with pytest.raises(ValueError, match="status must be 200"):
        download_authorized_artifact(
            "https://archives.nseindia.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )


def test_compressed_response_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(request, headers={"content-encoding": "gzip"})

    with pytest.raises(ValueError, match="compressed response"):
        download_authorized_artifact(
            "https://archives.nseindia.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )


def test_unallowlisted_host_rejected_before_transport() -> None:
    called = False

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return _response(request)

    with pytest.raises(ValueError, match="not allowlisted"):
        download_authorized_artifact(
            "https://example.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )
    assert called is False


def test_invalid_content_type_rejected() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response(request, headers={"content-type": "application/json"})

    with pytest.raises(ValueError, match="content type"):
        download_authorized_artifact(
            "https://archives.nseindia.com/daily.csv",
            _policy(),
            _transport=httpx.MockTransport(handler),
        )
