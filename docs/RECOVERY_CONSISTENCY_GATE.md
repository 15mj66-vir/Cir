# Recovery Consistency Gate

`validate_recovery_consistency` evaluates the durable paper order ledger, protective audit and service checkpoint before a supervisor may declare paper-monitoring recovery ready.

The gate fails closed if snapshot/event versions disagree, the checkpoint is absent or still requires recovery, the last checkpoint outcome is not OK, an audit row references an unknown order, or an audit timestamp is newer than the checkpoint. It reports counts and issues; it does not repair or mutate any source.

This is a preflight consistency check, not an atomic transaction across the three SQLite files. Run it while the service is stopped or under a single-process maintenance lock; otherwise another writer can change a source immediately after validation. It does not prove exchange/broker position parity, market-data freshness, audit tamper resistance, or live execution readiness.


## Protective service integration

The service accepts an optional `recovery_check` callback. When supplied, a failed report trips the market-data breaker and prevents the mark provider from running. This callback is optional for backwards compatibility; deployments must explicitly wire it with the same ledger, checkpoint and audit databases.

The validator is read-only and does not repair state. Run it under a single-process maintenance lock: the three SQLite stores are separate databases, so this is not an atomic cross-database transaction and another process could mutate a store immediately after validation. It does not establish broker/exchange position parity or live-trading readiness.


## Breaker and audit idempotency

The recovery validator can also receive the durable `MarketDataCircuitBreaker`; if its persisted state is OPEN, readiness is rejected until a healthy-evidence manual reset has been performed. Protective audit actions now carry deterministic UUIDv5 idempotency keys derived from order, action type and cycle/mark identity. Replaying the same monitoring cycle therefore does not append duplicate audit rows.

The breaker store and audit store are each single-node SQLite persistence. They do not provide distributed coordination or atomic commits spanning the order, audit, checkpoint and breaker databases. Keep a single active service writer and run recovery preflight under a maintenance lock.
