# Supervised Paper Protective Monitoring Service

`PaperProtectiveService` wraps the position monitor in an injectable supervised loop. Each cycle obtains feed health, updates the market-data circuit breaker, validates freshness of the health evidence, fetches marks and checks every open paper position. Unhealthy/stale feed blocks mark processing; missing/stale position marks produce degraded cycle status and alerts, never a fabricated exit. Unexpected provider/monitor exceptions trip the market-data breaker and are returned as ERROR cycles so the supervisor can alert and restart according to deployment policy.

The loop is not started automatically by importing the module. A process supervisor must own startup, shutdown, health endpoints, restart policy and alert delivery. The injected providers are interfaces only; no exchange data feed, broker, SMS, push, or email service is connected. The loop uses externally supplied stop_event and wait function for deterministic shutdown and testing.

Protective stop/target events remain simulated marks, not guaranteed market fills. For live deployment, broker-side protective orders (where supported), independent connectivity monitoring, durable shared breaker state, high-availability audit, alert escalation and operational runbooks are mandatory. This service is paper-only and does not submit orders.


## Integrated restart recovery

When a file-backed `SQLiteProtectiveCheckpoint` is supplied, the service now validates fresh HEALTHY feed evidence before it calls the position-mark provider. A new checkpoint or a restarted process begins in recovery-required mode. The first healthy cycle is reported as `RECOVERING` and does not process position marks. By default, the second consecutive healthy cycle clears recovery and monitoring may proceed. A blocked, degraded or error cycle resets the healthy streak. A gap longer than five service intervals re-arms recovery.

The checkpoint is optional for backwards compatibility; without it, the service retains its earlier in-memory behavior and does not provide durable restart recovery. The checkpoint persists monitoring progress, not open positions. Open positions must be restored independently through `SQLitePaperOrderLedger` when constructing `PaperOrderLifecycle(ledger=...)`.

This remains single-process/single-node SQLite persistence. Checkpoint, protective audit and order ledger are separate transactions; multi-process coordination, atomic cross-ledger recovery, duplicate cycle claims, durable breaker state and operational alerting remain outstanding. Do not treat this as live-trading readiness.
