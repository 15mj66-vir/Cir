# NSE + BSE + MCX Public Data Connectivity — MVP

**Product:** अखंड अर्थ परम AI ट्रेडिंग इंटेलिजेंस हब  
**Implementation branch:** `work/index-derivatives-hybrid-paper-mvp`  
**Mode:** public/free exchange pages and downloadable public files only.

## Implemented in this slice
- Official-host allowlist; redirects to non-official hosts are rejected before following.
- SQLite metadata connections are deterministically closed after initialization, save and health reads.
- NSE and BSE known daily UDiFF archive URL candidates for CM/FO/CD/commodity segments.
- MCX Bhavcopy and historical-data official pages are scanned for downloadable CSV/ZIP/XLS/DAT links.
- Retry with bounded exponential backoff; failed attempts are stored as health records.
- Download payloads stored under venue/date directories with SHA-256 content hashes.
- SQLite metadata index with URL, fetch time, status, size, hash and local path.
- A best-effort polling loop suitable for a supervised process/container.
- No API keys, login, OTP, broker credentials, paid subscription, or live order path.

## NSE source-format note — checked 25-Dec-2026

- The current official NSE derivatives report page is `https://www.nseindia.in/all-reports-derivatives`; include it in discovery alongside the older `.com` report URLs.
- The 24-Dec-2026 report page lists F&O UDiFF Common Bhavcopy Final ZIP, F&O Bhavcopy DAT, the F&O contract file, and corresponding CD/COM UDiFF and DAT reports. Discovery must preserve each raw format and report label; it must not treat a DAT file as CSV or assume all segments share one parser.
- NSE circular 64/2026 (21-Sep-2026) supersedes the earlier 12-Oct discontinuation date: legacy Extranet `.MS`/`.MD` and NNF broadcast Bhavcopy formats were extended to 16-Nov-2026. The newer `.DAT` dissemination has segment-specific paths/effective dates. Keep UDiFF ZIP and DAT as separate source-format adapters.

## Important limits
- Public website access is not a perpetual entitlement or uptime SLA. Exchanges may change URLs, formats, rate limits or access rules.
- This implementation collects public EOD/archive files; it is **not** a tick-by-tick, streaming quote, full-depth order book, or guaranteed live feed.
- NSE's public MCP/API availability and schema require a separately verified adapter before being treated as an operational source. It is not silently assumed here.
- MCX real-time/datafeed products and any fee-bearing datasets are excluded.
- A successful HTTP download is not proof that the file is valid market data. Downstream ingestion must validate schema, date, venue, segment, row counts and checksum before strategy use.
- Collector records are not marked entitled for live trading. Existing data-quality/risk gates remain fail-closed.

## Run locally
```bash
pip install -e ".[dev]"
akhand-exchange-data collect --data-dir ./data/exchange\nakhand-exchange-data health --data-dir ./data/exchange\nakhand-exchange-data run --data-dir ./data/exchange --interval 900
```

The CLI supports one-shot collection (`collect`), health inspection (`health`), and a best-effort polling loop (`run`). For an always-on process, run `akhand-exchange-data run --data-dir ./data/exchange --interval 900` under a supervisor that restarts failed processes. Do not run multiple overlapping workers against the same SQLite database. The service has not yet been deployed or started in a hosted runtime.

## Next engineering gates
1. Add mocked HTTP-response tests for download status, payload validation and retry behavior (no exchange scraping in CI).
2. Validate each downloaded exchange schema and segment/date mapping.
3. Add explicit request throttling and conditional GET/ETag support.
4. Add a service entrypoint, structured metrics and alert delivery.
5. Test an end-to-end run in the user's deployed runtime and confirm storage persistence.
6. Only then connect validated EOD datasets to historical research/backtesting. Public archive downloads do not authorize live execution.
