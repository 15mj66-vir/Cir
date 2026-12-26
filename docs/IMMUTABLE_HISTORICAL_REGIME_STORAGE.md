# Immutable Historical Regime Storage

## Purpose

Persist deterministic historical regime mapping artifacts in SQLite without
allowing an existing mapping ID to be overwritten. This is a storage primitive,
not a production database deployment or scheduler.

## Contract

- Accept only research-only artifacts produced by the historical mapping layer.
- Require lowercase SHA-256 mapping and source-data identifiers.
- Serialize the complete artifact as canonical JSON and store a separate payload
  SHA-256 for integrity verification.
- First insert returns true. Repeating the exact same mapping ID and payload
  returns false without adding a row. Reusing an ID with different content
  raises MappingConflictError.
- Loading verifies the stored payload digest and that the payload mapping ID
  matches the primary key. Missing IDs return null.
- No update or delete API is exposed by this repository.

## Transaction and operational boundaries

The caller supplies and owns the SQLite connection. Inserts run inside the
connection transaction context. The store initializes its table and commits
that schema setup. The caller is responsible for connection lifecycle, file
permissions, backups, encryption at rest, WAL and synchronous settings,
concurrency policy, retention, and disaster recovery. A caller with direct
database write access can still tamper with data; digest verification detects
payload changes when read but is not a signature or access-control system.

## Safety

Research-only persistence. No broker connectivity, order placement, strategy
ranking, promotion, forecast, or live execution. SQLite tests use in-memory
databases and do not certify production durability or concurrent multi-process
behavior.
