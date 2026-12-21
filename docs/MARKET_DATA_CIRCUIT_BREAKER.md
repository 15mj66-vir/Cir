# Market Data Sequence Integrity and Circuit Breaker

Feed health now optionally compares the current sequence with the previous sequence. Repeated, regressing, or skipped sequence numbers mark the feed DOWN; the caller must recover/replay missing data before resuming.

`MarketDataCircuitBreaker` latches OPEN whenever it observes a DEGRADED or DOWN feed. A healthy heartbeat alone does not close it. Reset requires an explicit operator identity and healthy evidence timestamped no earlier than the trip. New proposal permission requires both a CLOSED breaker and a HEALTHY current feed.

This is an in-process reference implementation. It is not durable across restarts, distributed across workers, or wired into the paper order lifecycle yet. Production needs durable shared state, authenticated operator identity, audit events, sequence recovery, and a single authoritative gate checked immediately before proposal creation and execution. Existing positions need separate protective monitoring even while new proposals are blocked.
