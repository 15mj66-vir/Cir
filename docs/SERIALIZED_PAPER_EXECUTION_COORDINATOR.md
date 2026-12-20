# Serialized Paper Execution Coordinator

`PaperExecutionCoordinator` serializes the preflight and paper-submit sequence within one Python process. It samples the current breaker provider, recovery provider and persisted kill-switch state while holding its coordinator lock, evaluates the unified safety gate, then delegates to the existing paper engine.

The SQLite paper ledger continues to enforce the durable kill-switch check and unique proposal ID inside `BEGIN IMMEDIATE`, so concurrent or restarted submissions cannot create duplicate fills for the same proposal.

## Guarantees and boundaries

- One coordinator instance serializes callers within its process.
- SQLite serializes ledger writes and enforces unique proposal consumption across engine instances sharing that database.
- A persisted kill-switch trip is checked again in the ledger transaction.
- Breaker and recovery providers are sampled immediately before submit, but they are not transactionally coupled to the paper ledger.
- This is not a distributed lock, multi-database atomic transaction, exchange order router, or live-trading authorization.
- Run one active coordinator per process and keep execution paper-only until cross-service state versioning/transactional coordination and independent operational validation exist.
