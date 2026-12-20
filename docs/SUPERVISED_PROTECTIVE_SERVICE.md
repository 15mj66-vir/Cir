# Supervised Paper Protective Monitoring Service

`PaperProtectiveService` wraps the position monitor in an injectable supervised loop. Each cycle obtains feed health, updates the market-data circuit breaker, validates freshness of the health evidence, fetches marks and checks every open paper position. Unhealthy/stale feed blocks mark processing; missing/stale position marks produce degraded cycle status and alerts, never a fabricated exit. Unexpected provider/monitor exceptions trip the market-data breaker and are returned as ERROR cycles so the supervisor can alert and restart according to deployment policy.

The loop is not started automatically by importing the module. A process supervisor must own startup, shutdown, health endpoints, restart policy and alert delivery. The injected providers are interfaces only; no exchange data feed, broker, SMS, push, or email service is connected. The loop uses externally supplied stop_event and wait function for deterministic shutdown and testing.

Protective stop/target events remain simulated marks, not guaranteed market fills. For live deployment, broker-side protective orders (where supported), independent connectivity monitoring, durable shared breaker state, high-availability audit, alert escalation and operational runbooks are mandatory. This service is paper-only and does not submit orders.
