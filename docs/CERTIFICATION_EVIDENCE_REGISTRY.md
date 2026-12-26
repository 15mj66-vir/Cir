# Certification Evidence Registry and Dashboard

## Purpose
Persist research certification outcomes as append-only SQLite events, verify a
SHA-256 predecessor chain, and expose a compact dashboard snapshot.

## Evidence contract
- Requires a stable certification ID, an allowed status, research_only=true,
  and live_trading_enabled=false.
- Captures reason, source counts, reconciliation status, lineage, storage and
  signature evidence when supplied.
- Repeated identical certification IDs are idempotent. Reusing an ID with
  different evidence is rejected.
- SQLite triggers reject ordinary UPDATE and DELETE statements.
- Each event hash covers sequence, UTC recorded time, previous event hash and
  canonical JSON payload.

## Dashboard
Reports total, certified and blocked counts, pass rate, recent evidence,
event hashes, and explicit research-only/live-trading-disabled flags.

## Security boundary
This is tamper-evident, not immutable WORM storage. A privileged actor able to
modify the database file, schema, triggers or journal can rewrite history.
Production requires filesystem/IAM controls, independent backups, external
audit-log replication, key-backed signatures and retention policy. Never store
broker credentials, API keys or other secrets in evidence payloads.

The registry does not certify market-data truth, entitlement, exchange
authenticity, data completeness, statistical edge or portfolio readiness.
It is an audit layer only; no broker integration, orders or live execution
are enabled.


## Ingestion pipeline integration
Use `record_ingestion_result(registry, pipeline_result)` after
`run_historical_ingestion_pipeline(...)` returns. The adapter derives a stable
evidence ID from the canonical pipeline result, so retrying the same result is
idempotent. If any evidence changes, the ID changes and a distinct event is
recorded.

`build_source_diagnostics(...)` projects observed fields only:
- Storage status, SHA-256, byte size, parsed record count and lineage ID.
- Calendar signature verification status and returned signature evidence.
- Explicit ingestion issue text, when present.

A source is marked `verified` only when storage and its calendar signature
both report verified. It is `blocked` when an ingestion issue exists or storage
is not verified; otherwise it remains `pending`. Overall cross-source
reconciliation remains a separate certification status and does not falsely
mark each source's ingestion gates as failed.

No missing-data counts, freshness, exchange session gaps, duplicate counts,
OHLCV anomaly counts or provider authenticity are inferred by this dashboard.
Those fields should be added only when upstream validators emit auditable
evidence for them.


## Historical data quality diagnostics
The ingestion adapter now unwraps the nested certification result and records
validator-produced evidence per source: structural OHLCV status and issue-code
counts, exchange-session status and issue-code counts, and artifact provenance
status. Cross-source reconciliation diagnostics preserve missing-record counts
per source and conflict participation counts, plus the full reconciliation
report. These values are copied from upstream validator outputs; the dashboard
does not synthesize missing bars or infer market-data freshness.

A source is `verified` only when its storage, signed-calendar verification,
and source certification stages pass. It is `blocked` on an ingestion issue,
storage failure, or failed source certification; otherwise it remains
`pending`. Reconciliation remains a separate dataset-level gate.


## Read-only API endpoint
The authenticated API exposes `GET /v1/research/historical-data/evidence?limit=20`.
It returns the recent evidence snapshot, certification pass/block totals, and a
fresh hash-chain verification result. The endpoint is read-only and does not
start ingestion, modify evidence, choose a canonical source, or enable broker
orders. It uses the API's existing bearer-token authentication. Keep the token
on a trusted server; never embed it in browser-side code.
