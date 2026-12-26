# Durable paper ledger and order lifecycle

The paper execution path now has a SQLite-backed ledger in
`akhand_arth.paper_ledger.SQLitePaperLedger`. It is local research
infrastructure only: it has no broker integration and cannot send live orders.

## Durable records

- `create_order` persists an approved paper order in `OPEN` state.
- `record_fill` persists a completed simulated fill as `FILLED`.
- SQLite primary-key and unique constraints protect order IDs and approval
  request IDs across process restarts.
- The complete simulated fill payload is retained as JSON for audit/recovery.
- Reopening the ledger against the same database file recovers prior records.

## Lifecycle

Allowed state transitions:

- `OPEN -> PARTIAL | FILLED | CANCELLED`
- `PARTIAL -> PARTIAL | FILLED | CANCELLED`
- `FILLED -> CLOSED`
- `CLOSED` and `CANCELLED` are terminal.

Partial and filled transitions require explicit cumulative filled quantity.
Quantities cannot move backwards; PARTIAL must remain below total quantity;
FILLED must equal total quantity. State changes occur inside SQLite
transactions.

## Safety boundaries and remaining work

- This ledger is paper-only and is not a live broker order ledger.
- `record_fill` records a completed simulated fill; it does not model market
  partial fills from a broker.
- The in-memory `PaperPositionLedger` remains a simple immutable snapshot;
  use SQLitePaperLedger when persistence is required.
- Durable cash accounting, fees/charges reconciliation, mark-to-market,
  corporate actions, position netting, exit fill simulation, concurrency stress
  tests and backup/restore procedures remain outstanding.
- The database file needs an operator-selected secure path and backup policy.
