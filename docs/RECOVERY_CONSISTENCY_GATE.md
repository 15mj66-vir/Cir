# Recovery Consistency Gate

`validate_recovery_consistency` evaluates the durable paper order ledger, protective audit and service checkpoint before a supervisor may declare paper-monitoring recovery ready.

The gate fails closed if snapshot/event versions disagree, the checkpoint is absent or still requires recovery, the last checkpoint outcome is not OK, an audit row references an unknown order, or an audit timestamp is newer than the checkpoint. It reports counts and issues; it does not repair or mutate any source.

This is a preflight consistency check, not an atomic transaction across the three SQLite files. Run it while the service is stopped or under a single-process maintenance lock; otherwise another writer can change a source immediately after validation. It does not prove exchange/broker position parity, market-data freshness, audit tamper resistance, or live execution readiness.
