# Durable Paper Execution Ledger

The paper execution module now supports an optional SQLite-backed ledger.

- SQLitePaperLedger persists simulated fills and kill-switch state across process restarts.
- proposal_id is a primary key, so duplicate fill insertion is rejected.
- Fill insertion uses a SQLite BEGIN IMMEDIATE transaction and checks the persisted kill-switch state in that transaction.
- PaperExecutionEngine(ledger=...) uses the ledger for durable duplicate and kill-switch enforcement.

Use an access-controlled durable volume and backups. SQLite is a local single-node ledger, not a distributed execution coordinator. Approval identity is not cryptographically signed or separately persisted as a full audit event. No broker adapter, exchange quote validation, live order route, stop-loss watcher, or real-fill reconciliation exists. Paper fill price is the proposal's assumed entry price, not an exchange fill.

Before production: use a managed transactional database, authenticated approval service, append-only audit log, multi-process concurrency tests, quote freshness/provenance checks, instrument/lot validation, independent risk veto, and broker reconciliation. Live mode remains unsupported.
