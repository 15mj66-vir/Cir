# Unified Paper Execution Safety Gate

`evaluate_execution_guard` combines the independent controls immediately before a paper submit:

- Explicit human YES approval bound to the exact proposal hash.
- Risk decision allowed, with approved lot quantity matching the proposal.
- Planned loss within the risk decision maximum.
- Unexpired proposal and valid approval timestamp.
- Market-data breaker CLOSED.
- Kill switch ARMED.
- Durable recovery consistency marked ready.

`submit_with_execution_guard` denies on any failed control, then delegates to the existing paper-only execution engine. The engine still performs its own proposal expiry, approval, loss-budget, duplicate-proposal and durable kill-switch checks.

This is a local in-process preflight, not an atomic transaction across risk, broker market data, recovery databases and the paper ledger. A breaker or recovery state could change immediately after preflight; production-grade execution requires a single serialized coordinator or transactional state/version checks across all relevant controls. The feature remains paper-only and does not establish broker execution readiness.
