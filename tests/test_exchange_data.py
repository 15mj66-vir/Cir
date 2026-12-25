import sqlite3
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
