# Durable Research Artifact Pipeline

This layer connects the deterministic Market Intelligence, Quant Research and Risk Guardian handlers using the existing SQLite department queue and a separate append-only research artifact database.

## Workflow

1. `enqueue_market_task(...)` accepts the market input, source references, correlation ID and optional planned-risk request.
2. Market Intelligence verifies that the input's `source_ref` is explicitly declared by the task envelope, validates bars/freshness and stores a durable artifact.
3. The Market handler enqueues a Quant Research task containing only the market artifact ID and the planned-risk request.
4. Quant Research loads and scope-checks the Market artifact, creates its own durable finding artifact and enqueues the Risk Guardian task.
5. Risk Guardian loads and scope-checks both upstream artifacts, evaluates evidence continuity and planned risk, and stores a final `veto` or `review_required` artifact.

All artifacts and tasks share the same correlation ID. Stable stage IDs make retries idempotent. A retry reuses an already persisted artifact and repeats the downstream enqueue, so a crash between artifact persistence and queue enqueue can recover on the next attempt.

## Storage guarantees and limits

- Artifacts are append-only through the application API; reusing an artifact ID with changed content is rejected.
- Each artifact has a canonical SHA-256 content fingerprint checked on read.
- SQLite uses WAL, FULL synchronous mode, a primary-key uniqueness constraint and a correlation index.
- Task envelopes remain immutable and can be retrieved by department scope for provenance checks.
- Queue and artifact databases are separate SQLite transactions, not a distributed transaction. Recovery relies on stable IDs, immutable records and handler retries.
- This is single-host storage. It is not a multi-host distributed database or tamper-proof external audit ledger.

## Safety boundary

- Only caller-supplied market bars are analysed; no live exchange feed is connected.
- A missing planned-risk request is a Risk Guardian veto.
- A passing Risk Guardian result is only `review_required`, never trade approval.
- Human YES/NO approval, proposal hash validation, paper broker data-quality/risk checks and kill switch remain mandatory.
- No broker order route, live execution, scheduler or unbounded worker loop is introduced.
