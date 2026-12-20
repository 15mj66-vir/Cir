# Paper Open-Position Protective Monitor

`PaperProtectiveMonitor` iterates all currently open paper positions and requires explicit marks with source, observation timestamp and receive timestamp. Fresh, ordered, finite positive marks are passed to the existing stop/target state machine. Stop retains priority if both stop and target are crossed. Each check is audited.

Missing or stale marks create ALERT events and leave the position open; the monitor never fabricates a price or pretends an exit occurred. Future-dated, unordered, duplicate, unknown-order and invalid-price marks are rejected. This is a paper simulation only: a mark-triggered exit is not an exchange fill and does not model slippage, gaps, liquidity or broker acknowledgement.

The audit is local SQLite and not a tamper-proof compliance log. The monitor is a callable check, not a continuously running service or broker-connected stop watcher. Production requires a supervised scheduler, authoritative market feed, independent broker-side protective orders where supported, reconnect handling, alert delivery, durable shared audit and operational escalation. A missing feed must never be interpreted as a safe position.
