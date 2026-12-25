from datetime import date

from akhand_arth.exchange_data import _official, dated_candidates


def test_official_host_allowlist():
    assert _official("https://www.nseindia.com/all-reports")
    assert _official("https://nsearchives.nseindia.in/content/cm/file.zip")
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
