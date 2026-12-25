import hashlib
import json
import sys
from datetime import date
from pathlib import Path
from urllib.request import Request

import pytest

import akhand_arth.exchange_data as exchange_data
from akhand_arth.exchange_data import (
    DownloadRecord,
    ExchangeDataCollector,
    _get,
    _official,
    _OfficialRedirectHandler,
    dated_candidates,
    discover_links,
    main,
    run_forever,
)


def test_official_host_allowlist():
    assert _official("https://www.nseindia.com/all-reports")
    assert _official("https://nsearchives.nseindia.in/content/cm/file.zip")
    assert _official("https://www.nseindia.in/all-reports-derivatives")
    assert _official("https://nsearchives.nseindia.com/content/fo/file.zip")
    assert _official("https://www.bseindia.com/markets/MarketInfo/BhavCopy")
    assert _official("https://www.mcxindia.com/market-data/bhavcopy")
    assert not _official("https://example.com/file.csv")
    assert not _official("https://nseindia.com.example.org/file.csv")


def test_nse_daily_candidates_are_date_specific():
    urls = dated_candidates("NSE", date(2026, 12, 24))
    assert len(urls) == 4
    assert all("20261224" in url for url in urls)
    assert any("/content/fo/" in url for url in urls)


def test_bse_daily_candidates_are_date_specific():
    urls = dated_candidates("BSE", date(2026, 12, 24))
    assert len(urls) == 4
    assert all("20261224" in url for url in urls)


def test_mcx_uses_official_page_discovery_not_guessed_api():
    assert dated_candidates("MCX", date(2026, 12, 24)) == []


def test_official_host_allowlist_rejects_missing_host_and_non_exchange_suffixes():
    assert not _official("https:///missing-host.csv")
    assert not _official("https://notnseindia.com/file.csv")
    assert not _official("https://evil.example/nseindia.com/file.csv")


def test_redirect_handler_refuses_redirect_to_non_official_host():
    handler = _OfficialRedirectHandler()
    request = Request("https://www.nseindia.com/file.zip")
    with pytest.raises(ValueError, match="non-official host"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://attacker.example/file.zip"
        )


def test_get_refuses_non_official_origin_before_network():
    with pytest.raises(ValueError, match="refusing non-official host"):
        _get("https://example.com/public.csv")


def test_get_uses_official_redirect_guard_and_returns_response(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def read(self):
            return b"date,close\n2026-12-24,100\n"

        def geturl(self):
            return "https://www.nseindia.com/public.csv"

    class Opener:
        def open(self, request, timeout):
            assert request.full_url.startswith("https://www.nseindia.com/")
            assert timeout == 3
            return Response()

    captured = {}

    def build_opener(handler):
        captured["handler"] = handler
        return Opener()

    monkeypatch.setattr(exchange_data.urllib.request, "build_opener", build_opener)
    status, body = _get("https://www.nseindia.com/public.csv", timeout=3, retries=1)
    assert status == 200
    assert body.startswith(b"date,close")
    assert isinstance(captured["handler"], _OfficialRedirectHandler)


def test_get_retries_transient_network_failures_and_raises(monkeypatch):
    attempts = []

    class Opener:
        def open(self, request, timeout):
            attempts.append(request.full_url)
            raise OSError("temporary network error")

    monkeypatch.setattr(exchange_data.urllib.request, "build_opener", lambda handler: Opener())
    monkeypatch.setattr(exchange_data.time, "sleep", lambda _: None)
    with pytest.raises(RuntimeError, match="3 attempts"):
        _get("https://www.nseindia.com/public.csv", retries=3)
    assert len(attempts) == 3


def test_discover_links_extracts_only_supported_official_files(monkeypatch):
    body = b"""
    <a href='/files/equity.csv'>Equity</a>
    <a href='https://nsearchives.nseindia.in/fno.zip'>FNO</a>
    <a href='/files/index.xlsx'>Index</a>
    <a href='/files/readme.txt'>Readme</a>
    <a href='https://outside.example/file.csv'>External</a>
    """
    monkeypatch.setattr(exchange_data, "_get", lambda url: (200, body))
    urls = discover_links("NSE", ["https://www.nseindia.com/reports"])
    assert urls == [
        "https://nsearchives.nseindia.in/fno.zip",
        "https://www.nseindia.com/files/equity.csv",
        "https://www.nseindia.com/files/index.xlsx",
    ]


def test_discover_links_skips_non_200_pages(monkeypatch):
    monkeypatch.setattr(exchange_data, "_get", lambda url: (404, b""))
    assert discover_links("NSE", ["https://www.nseindia.com/missing"]) == []


def test_collector_downloads_archives_hashes_and_deduplicates(tmp_path, monkeypatch):
    payload = b"symbol,close\nNIFTY,25000\n"
    monkeypatch.setattr(exchange_data, "_get", lambda url: (200, payload))
    collector = ExchangeDataCollector(tmp_path)
    url = "https://www.nseindia.com/files/indices.csv"
    first = collector.fetch_url("NSE", url)
    second = collector.fetch_url("NSE", url)
    expected_hash = hashlib.sha256(payload).hexdigest()
    assert first.status == "downloaded"
    assert first.http_status == 200
    assert first.bytes_count == len(payload)
    assert first.sha256 == expected_hash
    assert Path(first.local_path).read_bytes() == payload
    assert second.local_path == first.local_path
    assert collector.health()["counts"][0]["count"] == 1


def test_collector_persists_failed_download_and_health_counts(tmp_path, monkeypatch):
    monkeypatch.setattr(
        exchange_data,
        "_get",
        lambda url: (_ for _ in ()).throw(RuntimeError("HTTP 403 denied")),
    )
    collector = ExchangeDataCollector(tmp_path)
    record = collector.fetch_url("NSE", "https://www.nseindia.com/denied.csv")
    assert record.status == "failed"
    assert "403" in record.message
    health = collector.health()
    assert health["counts"] == [
        {
            "venue": "NSE",
            "status": "failed",
            "count": 1,
            "last_seen": record.fetched_at,
        }
    ]


def test_collector_rejects_empty_http_body(tmp_path, monkeypatch):
    monkeypatch.setattr(exchange_data, "_get", lambda url: (200, b""))
    collector = ExchangeDataCollector(tmp_path)
    record = collector.fetch_url("NSE", "https://www.nseindia.com/empty.csv")
    assert record.status == "failed"
    assert "empty response" in record.message


def test_collector_rejects_non_200_http_status(tmp_path, monkeypatch):
    monkeypatch.setattr(exchange_data, "_get", lambda url: (403, b"denied"))
    collector = ExchangeDataCollector(tmp_path)
    record = collector.fetch_url("NSE", "https://www.nseindia.com/blocked.csv")
    assert record.status == "failed"
    assert "HTTP 403" in record.message


def test_collect_combines_dated_and_discovered_links(tmp_path, monkeypatch):
    collector = ExchangeDataCollector(tmp_path)
    day = date(2026, 12, 24)
    monkeypatch.setattr(
        exchange_data, "dated_candidates",
        lambda venue, target_day: [f"https://www.nseindia.com/{venue.lower()}-daily.zip"],
    )
    monkeypatch.setattr(
        exchange_data, "discover_links",
        lambda venue, pages: [f"https://www.nseindia.com/{venue.lower()}-archive.csv"],
    )
    calls = []

    def fake_fetch(venue, url):
        calls.append((venue, url))
        return DownloadRecord(venue, url, "2026-12-25T00:00:00+00:00",
                              "downloaded", 200, 1, "a" * 64, "/tmp/file")

    monkeypatch.setattr(collector, "fetch_url", fake_fetch)
    result = collector.collect(venues=("NSE",), day=day)
    assert len(result) == 2
    assert {url for _, url in calls} == {
        "https://www.nseindia.com/nse-daily.zip",
        "https://www.nseindia.com/nse-archive.csv",
    }


def test_collect_continues_with_dated_candidates_when_page_discovery_fails(
    tmp_path, monkeypatch
):
    collector = ExchangeDataCollector(tmp_path)
    monkeypatch.setattr(
        exchange_data, "dated_candidates",
        lambda venue, day: ["https://www.nseindia.com/daily.csv"],
    )
    monkeypatch.setattr(
        exchange_data, "discover_links",
        lambda venue, pages: (_ for _ in ()).throw(RuntimeError("page blocked")),
    )
    calls = []
    monkeypatch.setattr(
        collector, "fetch_url",
        lambda venue, url: calls.append((venue, url)) or DownloadRecord(
            venue, url, "2026-12-25T00:00:00+00:00",
            "failed", None, 0, None, None, "network denied",
        ),
    )
    out = collector.collect(venues=("NSE",), day=date(2026, 12, 24))
    assert len(out) == 1
    assert calls == [("NSE", "https://www.nseindia.com/daily.csv")]


def test_collect_rejects_unsupported_venue(tmp_path):
    collector = ExchangeDataCollector(tmp_path)
    with pytest.raises(ValueError, match="unsupported venue"):
        collector.collect(venues=("NYSE",), day=date(2026, 12, 24))


def test_run_forever_rejects_short_poll_interval():
    with pytest.raises(ValueError, match=">= 60"):
        run_forever("./unused-exchange-data-test", interval_seconds=59)


def test_run_forever_runs_collection_and_logs_health_once(monkeypatch):
    class StopLoop(Exception):
        pass

    class FakeCollector:
        def __init__(self, data_dir):
            self.data_dir = data_dir

        def collect(self):
            return [
                DownloadRecord("NSE", "https://www.nseindia.com/x.csv", "now",
                               "downloaded", 200, 3, "b" * 64, "/tmp/x.csv")
            ]

        def health(self):
            return {"counts": []}

    monkeypatch.setattr(exchange_data, "ExchangeDataCollector", FakeCollector)
    def stop_loop(_interval):
        raise StopLoop

    monkeypatch.setattr(exchange_data.time, "sleep", stop_loop)
    with pytest.raises(StopLoop):
        run_forever("./unused-exchange-data-test", interval_seconds=60)


def test_cli_health_collect_and_run_commands(monkeypatch, tmp_path, capsys):
    collector = ExchangeDataCollector(tmp_path / "cli")
    monkeypatch.setattr(exchange_data, "ExchangeDataCollector", lambda data_dir: collector)
    monkeypatch.setattr(
        sys, "argv",
        ["akhand-exchange-data", "health", "--data-dir", str(tmp_path)],
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)["counts"] == []

    record = DownloadRecord(
        "NSE", "https://www.nseindia.com/file.csv", "now",
        "downloaded", 200, 4, "c" * 64, "/tmp/file.csv",
    )
    monkeypatch.setattr(collector, "collect", lambda day: [record])
    monkeypatch.setattr(
        sys, "argv",
        ["akhand-exchange-data", "collect", "--data-dir", str(tmp_path), "--date", "2026-12-24"],
    )
    assert main() == 0
    assert json.loads(capsys.readouterr().out)[0]["status"] == "downloaded"

    monkeypatch.setattr(exchange_data, "run_forever", lambda data_dir, interval: None)
    monkeypatch.setattr(
        sys, "argv",
        ["akhand-exchange-data", "run", "--data-dir", str(tmp_path), "--interval", "60"],
    )
    assert main() == 0


def test_cli_collect_returns_two_when_no_file_downloaded(monkeypatch, tmp_path, capsys):
    collector = ExchangeDataCollector(tmp_path / "cli-failed")
    failed = DownloadRecord(
        "NSE", "https://www.nseindia.com/blocked.csv", "now",
        "failed", None, 0, None, None, "403 denied",
    )
    monkeypatch.setattr(exchange_data, "ExchangeDataCollector", lambda data_dir: collector)
    monkeypatch.setattr(collector, "collect", lambda day: [failed])
    monkeypatch.setattr(
        sys, "argv",
        ["akhand-exchange-data", "collect", "--data-dir", str(tmp_path), "--date", "2026-12-24"],
    )
    assert main() == 2
    assert json.loads(capsys.readouterr().out)[0]["status"] == "failed"



def test_get_rejects_non_official_final_response_url(monkeypatch):
    class Response:
        status = 200

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def read(self):
            return b"unexpected"

        def geturl(self):
            return "https://attacker.example/payload"

    class Opener:
        def open(self, _request, timeout):
            return Response()

    monkeypatch.setattr(
        exchange_data.urllib.request, "build_opener", lambda *_handlers: Opener()
    )
    with pytest.raises(ValueError, match="final non-official host"):
        _get("https://www.nseindia.com/redirect", retries=1)


def test_nse_discovery_includes_current_official_derivatives_page():
    assert "https://www.nseindia.in/all-reports-derivatives" in (
        exchange_data.DEFAULT_PAGES["NSE"]
    )
