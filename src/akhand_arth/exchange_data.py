"""Free/public exchange EOD collector. No paid feeds, credentials, or trading use by itself.

Only official exchange hosts are accepted. Downloads are archived locally with hashes.
The collector intentionally does not pretend public EOD files are streaming/tick data.
"""
from __future__ import annotations

import hashlib
import json
import logging
import sqlite3
import time
import urllib.error
import urllib.request
from collections.abc import Iterable
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse

LOG = logging.getLogger(__name__)
USER_AGENT = "AkhandArthPublicDataCollector/0.1 (+public exchange EOD archive retrieval)"
ALLOWED_HOSTS = {
    "nseindia.com",
    "nseindia.in",
    "nsearchives.nseindia.in",
    "nsearchives.nseindia.com",
    "bseindia.com",
    "mcxindia.com",
}
DEFAULT_PAGES = {
    "NSE": (
        "https://www.nseindia.in/all-reports",
        "https://www.nseindia.in/all-reports-derivatives",
        "https://www.nseindia.com/all-reports",
        "https://www.nseindia.com/resources/historical-reports-capital-market-daily-monthly-archives",
    ),
    "BSE": ("https://www.bseindia.com/markets/MarketInfo/BhavCopy", "https://www.bseindia.com/markets/Equity/EQReports/StockPrcHistori"),
    "MCX": ("https://www.mcxindia.com/market-data/bhavcopy", "https://www.mcxindia.com/market-data/historical-data"),
}

@dataclass(frozen=True)
class DownloadRecord:
    venue: str
    url: str
    fetched_at: str
    status: str
    http_status: int | None
    bytes_count: int
    sha256: str | None
    local_path: str | None
    message: str = ""

class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)

def _official(url: str) -> bool:
    host = (urlparse(url).hostname or "").lower()
    return any(host == allowed or host.endswith("." + allowed) for allowed in ALLOWED_HOSTS)

class _OfficialRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _official(newurl):
            raise ValueError(f"refusing redirect to non-official host: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _OfficialRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Reject redirects before following them to a non-exchange host."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _official(newurl):
            raise ValueError(f"refusing redirect to non-official host: {newurl}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _get(url: str, timeout: int = 25, retries: int = 3) -> tuple[int, bytes]:
    if not _official(url):
        raise ValueError(f"refusing non-official host: {url}")
    last: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
            opener = urllib.request.build_opener(_OfficialRedirectHandler())
            with opener.open(req, timeout=timeout) as response:
                if not _official(response.geturl()):
                    raise ValueError(f"refusing final non-official host: {response.geturl()}")
                return response.status, response.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last = exc
            if attempt + 1 < retries:
                time.sleep(min(2 ** attempt, 8))
    raise RuntimeError(f"request failed after {retries} attempts: {last}") from last

def discover_links(venue: str, pages: Iterable[str]) -> list[str]:
    """Discover only CSV/ZIP/XLS(X)/DAT links on the exchange's own public pages."""
    found: set[str] = set()
    for page in pages:
        status, body = _get(page)
        if status != 200:
            continue
        parser = _Links()
        parser.feed(body.decode("utf-8", errors="replace"))
        for href in parser.hrefs:
            url = urljoin(page, href)
            path = urlparse(url).path.lower()
            if _official(url) and path.endswith((".csv", ".zip", ".xlsx", ".xls", ".dat")):
                found.add(url)
    return sorted(found)

def dated_candidates(venue: str, day: date) -> list[str]:
    """Known public UDiFF daily archive patterns; candidates are verified by HTTP status."""
    d = day.strftime("%Y%m%d")
    if venue == "NSE":
        return [
            f"https://nsearchives.nseindia.in/content/cm/BhavCopy_NSE_CM_0_0_0_{d}_F_0000.csv.zip",
            f"https://nsearchives.nseindia.in/content/fo/BhavCopy_NSE_FO_0_0_0_{d}_F_0000.csv.zip",
            f"https://nsearchives.nseindia.in/content/com/BhavCopy_NSE_CO_0_0_0_{d}_F_0000.csv.zip",
            f"https://nsearchives.nseindia.in/archives/cd/bhav/BhavCopy_NSE_CD_0_0_0_{d}_F_0000.csv.zip",
        ]
    if venue == "BSE":
        return [
            f"https://www.bseindia.com/download/BhavCopy/Equity/BhavCopy_BSE_CM_0_0_0_{d}_F_0000.CSV",
            f"https://www.bseindia.com/download/BhavCopy/Derivative/BhavCopy_BSE_FO_0_0_0_{d}_F_0000.CSV",
            f"https://www.bseindia.com/bsedata/CIML_bhavcopy/BhavCopy_BSE_CD_0_0_0_{d}_F_0000.CSV",
            f"https://www.bseindia.com/download/BhavCopy/Commodity/Csv/BhavCopy_BSE_CO_0_0_0_{d}_F_0000.CSV",
        ]
    return []

class ExchangeDataCollector:
    def __init__(self, data_dir: str | Path, db_path: str | Path | None = None) -> None:
        self.data_dir = Path(data_dir)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = Path(db_path) if db_path else self.data_dir / "exchange_data.sqlite3"
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.db_path)
        con.execute("""CREATE TABLE IF NOT EXISTS downloads (
            id INTEGER PRIMARY KEY, venue TEXT NOT NULL, url TEXT NOT NULL,
            fetched_at TEXT NOT NULL, status TEXT NOT NULL, http_status INTEGER,
            bytes_count INTEGER NOT NULL, sha256 TEXT, local_path TEXT, message TEXT,
            UNIQUE(url, sha256))""")
        return con

    def _init_db(self) -> None:
        with closing(self._connect()) as con:
            with con:
                pass

    def _save(self, record: DownloadRecord) -> None:
        with closing(self._connect()) as con:
            with con:
                con.execute(
                "INSERT OR IGNORE INTO downloads "
                "(venue,url,fetched_at,status,http_status,bytes_count,sha256,local_path,message) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                    (record.venue, record.url, record.fetched_at, record.status,
                     record.http_status, record.bytes_count, record.sha256,
                     record.local_path, record.message),
                )

    def fetch_url(self, venue: str, url: str) -> DownloadRecord:
        now = datetime.now(UTC).isoformat()
        try:
            status, body = _get(url)
            if status != 200 or not body:
                raise RuntimeError(f"empty response or HTTP {status}")
            digest = hashlib.sha256(body).hexdigest()
            suffix = Path(urlparse(url).path).suffix or ".bin"
            folder = self.data_dir / venue.lower() / datetime.now(UTC).date().isoformat()
            folder.mkdir(parents=True, exist_ok=True)
            target = folder / f"{digest[:16]}{suffix}"
            if not target.exists():
                target.write_bytes(body)
            rec = DownloadRecord(
                venue, url, now, "downloaded", status, len(body), digest, str(target)
            )
        except Exception as exc:  # failure is persisted for health monitoring
            rec = DownloadRecord(venue, url, now, "failed", None, 0, None, None, str(exc))
        self._save(rec)
        return rec

    def collect(
        self,
        venues: Iterable[str] = ("NSE", "BSE", "MCX"),
        day: date | None = None,
    ) -> list[DownloadRecord]:
        day = day or date.today()
        results: list[DownloadRecord] = []
        for venue in venues:
            if venue not in DEFAULT_PAGES:
                raise ValueError(f"unsupported venue: {venue}")
            pages = DEFAULT_PAGES[venue]
            urls = set(dated_candidates(venue, day))
            try:
                urls.update(discover_links(venue, pages))
            except Exception as exc:
                LOG.warning("%s page discovery failed: %s", venue, exc)
            for url in sorted(urls):
                results.append(self.fetch_url(venue, url))
        return results

    def health(self) -> dict[str, object]:
        with closing(self._connect()) as con:
            with con:
                rows = con.execute(
                    "SELECT venue,status,COUNT(*),MAX(fetched_at) "
                    "FROM downloads GROUP BY venue,status"
                ).fetchall()
        return {
            "checked_at": datetime.now(UTC).isoformat(),
            "counts": [
                {"venue": r[0], "status": r[1], "count": r[2], "last_seen": r[3]}
                for r in rows
            ],
        }

def run_forever(data_dir: str | Path, interval_seconds: int = 900) -> None:
    """Best-effort poll loop. Use a supervised service/container for restart-on-crash."""
    if interval_seconds < 60:
        raise ValueError("interval_seconds must be >= 60")
    collector = ExchangeDataCollector(data_dir)
    while True:
        for record in collector.collect():
            LOG.info("%s %s %s bytes=%s sha256=%s", record.venue, record.status,
                     record.url, record.bytes_count, record.sha256)
        LOG.info("health=%s", json.dumps(collector.health(), sort_keys=True))
        time.sleep(interval_seconds)


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description="Collect free public NSE/BSE/MCX EOD files")
    parser.add_argument("command", choices=("collect", "health", "run"))
    parser.add_argument("--data-dir", default="./data/exchange")
    parser.add_argument("--interval", type=int, default=900)
    parser.add_argument("--date", help="ISO date YYYY-MM-DD; defaults to current date")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    collector = ExchangeDataCollector(args.data_dir)
    if args.command == "health":
        print(json.dumps(collector.health(), indent=2, sort_keys=True))
        return 0
    if args.command == "run":
        run_forever(args.data_dir, args.interval)
        return 0
    target_day = date.fromisoformat(args.date) if args.date else date.today()
    records = collector.collect(day=target_day)
    print(json.dumps([asdict(item) for item in records], indent=2))
    return 0 if any(item.status == "downloaded" for item in records) else 2


if __name__ == "__main__":
    raise SystemExit(main())
