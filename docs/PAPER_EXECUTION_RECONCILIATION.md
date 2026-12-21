# Paper Execution Ledger and Audit Reconciliation

## Purpose

`reconcile_paper_execution` is a read-only integrity check for the local paper
execution ledger and its hash-chained audit events. It is intended for restart
checks, operator review, and recovery triage.

## Checks performed

- Both stores must refer to the same file-backed SQLite database.
- The complete audit hash chain must verify.
- Every durable paper fill must have exactly one `paper_fill_recorded` event.
- Each matching event must agree with the fill on proposal hash, instrument,
  side, lots, lot size, assumed price, simulated flag, and execution mode.
- An audit fill event without a corresponding ledger fill is reported.

The result is an immutable report with counts, a consistency flag, and explicit
issues. The routine does not repair data, delete events, replay orders, reset a
kill switch, or contact a broker. Any inconsistency requires operator review;
it must not be interpreted as permission to execute.

## Limitations

This is a local SQLite paper-trading safeguard, not a distributed recovery
protocol or production broker reconciliation system. It does not prove that an
exchange accepted an order, that a real fill occurred, or that broker-side
positions match. Production needs broker order/fill reconciliation, durable
outbox/inbox semantics, signed operator identity, access controls, backups,
and independently monitored storage.
