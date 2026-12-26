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
