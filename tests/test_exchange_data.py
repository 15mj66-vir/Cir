import sqlite3
from urllib.error import URLError
from datetime import date
from urllib.request import Request

import pytest

from akhand_arth import exchange_data
from akhand_arth.exchange_data import (
    DownloadRecord,
    _official,
    _OfficialRedirectHandler,
    dated_candidates,
)


def test_official_host_allowlist():
    assert _official("https://www.nseindia.com/all-reports")
    assert _official("https://www.nseindia.in/all-reports-derivatives")
    assert _official("https://nsearchives.nseindia.in/content/cm/file.zip")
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



def test_redirect_handler_rejects_non_official_target():
    handler = _OfficialRedirectHandler()
    request = Request("https://www.nseindia.com/file.zip")
    with pytest.raises(ValueError, match="non-official host"):
        handler.redirect_request(
            request, None, 302, "Found", {}, "https://example.org/file.zip"
        )


def test_redirect_handler_allows_official_archive_target():
    handler = _OfficialRedirectHandler()
    request = Request("https://www.nseindia.com/file.zip")
    redirected = handler.redirect_request(
        request, None, 302, "Found", {}, "https://nsearchives.nseindia.com/file.zip"
    )
    assert redirected is not None
    assert redirected.full_url == "https://nsearchives.nseindia.com/file.zip"


def test_collector_closes_sqlite_connections_on_init_save_and_health(tmp_path, monkeypatch):
    real_connect = sqlite3.connect
    opened = []

    def tracked_connect(*args, **kwargs):
        connection = real_connect(*args, **kwargs)
        opened.append(connection)
        return connection

    monkeypatch.setattr(exchange_data.sqlite3, "connect", tracked_connect)
    collector = exchange_data.ExchangeDataCollector(tmp_path)
    collector._save(
        DownloadRecord(
            venue="NSE",
            url="https://www.nseindia.com/file.zip",
            fetched_at="2026-12-25T00:00:00+00:00",
            status="failed",
            http_status=None,
            bytes_count=0,
            sha256=None,
            local_path=None,
            message="test failure",
        )
    )
    collector.health()
    assert len(opened) == 3
    for connection in opened:
        with pytest.raises(sqlite3.ProgrammingError, match="closed database"):
            connection.execute("SELECT 1")



def test_nse_discovery_includes_current_official_derivatives_report_page():
    assert "https://www.nseindia.in/all-reports-derivatives" in exchange_data.DEFAULT_PAGES["NSE"]



class _FakeResponse:
    status = 200

    def __init__(self, body=b"payload", url="https://www.nseindia.com/file.csv"):
        self.body = body
        self.url = url

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def read(self):
        return self.body

    def geturl(self):
        return self.url


class _FakeOpener:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = 0

    def open(self, _request, timeout):
        self.calls += 1
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def test_get_rejects_non_official_initial_url():
    with pytest.raises(ValueError, match="non-official host"):
        exchange_data._get("https://example.org/file.csv", retries=1)


def test_get_reads_official_response(monkeypatch):
    opener = _FakeOpener([_FakeResponse(body=b"nse-data")])
    monkeypatch.setattr(
        exchange_data.urllib.request, "build_opener", lambda *_handlers: opener
    )
    assert exchange_data._get("https://www.nseindia.com/file.csv", retries=1) == (
        200,
        b"nse-data",
    )
    assert opener.calls == 1


def test_get_retries_transient_failure_then_succeeds(monkeypatch):
    opener = _FakeOpener([URLError("temporary"), _FakeResponse(body=b"ok")])
    monkeypatch.setattr(
        exchange_data.urllib.request, "build_opener", lambda *_handlers: opener
    )
    monkeypatch.setattr(exchange_data.time, "sleep", lambda _delay: None)
    assert exchange_data._get(
        "https://www.nseindia.com/file.csv", retries=2
    ) == (200, b"ok")
    assert opener.calls == 2


def test_discover_links_keeps_only_official_supported_files(monkeypatch):
    body = (
        b'<a href="/content/fo/final.zip">zip</a>'
        b'<a href="https://example.org/evil.csv">external</a>'
        b'<a href="/page">html</a>'
    )
    monkeypatch.setattr(exchange_data, "_get", lambda _url: (200, body))
    found = exchange_data.discover_links(
        "NSE", ["https://www.nseindia.in/all-reports-derivatives"]
    )
    assert found == ["https://www.nseindia.in/content/fo/final.zip"]


def test_fetch_url_persists_successful_payload_and_hash(tmp_path, monkeypatch):
    monkeypatch.setattr(
        exchange_data, "_get", lambda _url: (200, b"verified-fixture")
    )
    collector = exchange_data.ExchangeDataCollector(tmp_path)
    record = collector.fetch_url("NSE", "https://www.nseindia.com/file.csv")
    assert record.status == "downloaded"
    assert record.sha256 is not None
    assert record.local_path is not None
    assert (tmp_path / "nse" / record.fetched_at[:10] / (
        record.sha256[:16] + ".csv"
    )).exists()
    assert collector.health()["counts"][0]["status"] == "downloaded"


def test_fetch_url_records_failed_download(tmp_path, monkeypatch):
    def fail(_url):
        raise RuntimeError("fixture network failure")

    monkeypatch.setattr(exchange_data, "_get", fail)
    collector = exchange_data.ExchangeDataCollector(tmp_path)
    record = collector.fetch_url("NSE", "https://www.nseindia.com/file.csv")
    assert record.status == "failed"
    assert "fixture network failure" in record.message
    assert collector.health()["counts"][0]["status"] == "failed"


def test_collect_uses_dated_and_discovered_candidates(tmp_path, monkeypatch):
    collector = exchange_data.ExchangeDataCollector(tmp_path)
    monkeypatch.setattr(
        exchange_data, "dated_candidates", lambda _venue, _day: [
            "https://www.nseindia.com/dated.csv"
        ]
    )
    monkeypatch.setattr(
        exchange_data, "discover_links", lambda _venue, _pages: [
            "https://www.nseindia.com/discovered.zip"
        ]
    )
    seen = []
    monkeypatch.setattr(
        collector,
        "fetch_url",
        lambda venue, url: seen.append((venue, url)) or DownloadRecord(
            venue, url, "2026-12-25T00:00:00+00:00", "failed",
            None, 0, None, None, "fixture",
        ),
    )
    result = collector.collect(("NSE",), date(2026, 12, 24))
    assert len(result) == 2
    assert {url for _venue, url in seen} == {
        "https://www.nseindia.com/dated.csv",
        "https://www.nseindia.com/discovered.zip",
    }


def test_collect_rejects_unknown_venue(tmp_path):
    collector = exchange_data.ExchangeDataCollector(tmp_path)
    with pytest.raises(ValueError, match="unsupported venue"):
        collector.collect(("UNKNOWN",), date(2026, 12, 24))


def test_run_forever_rejects_too_frequent_polling(tmp_path):
    with pytest.raises(ValueError, match="interval_seconds"):
        exchange_data.run_forever(tmp_path, interval_seconds=10)
