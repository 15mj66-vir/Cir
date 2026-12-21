# Department Task Queue and Handoff Contract

## Purpose

`InMemoryTaskQueue` provides a bounded, thread-safe, single-process queue for an initial department-worker integration slice. `DepartmentTaskEnvelope` is the typed hand-off contract carried between departments.

## Handoff envelope

Every department task carries:

- `task_id`: stable task identity; duplicate IDs cannot be reused for different payloads.
- `department_id`: owning department.
- `correlation_id`: trace key connecting upstream and downstream work.
- `schema_version`: currently accepts version 1 only; unknown versions fail closed.
- `source_refs`: provenance references used to support the task.
- `created_at` and `expires_at`: timezone-aware task lifetime.
- `status`: explicit lifecycle state.
- `payload`: finite JSON-compatible domain payload.

## Worker lifecycle

1. A producer enqueues a task with a deadline.
2. A worker claims it and receives an expiring lease token.
3. The worker heartbeats while processing.
4. The worker acknowledges success or rejects with a reason.
5. Expired leases are reclaimed until the configured retry limit.
6. Expired tasks and exhausted retries become terminal states.

A stale worker cannot acknowledge or mutate a task after its lease has expired or been reclaimed. Duplicate task submission with the same ID and same payload is idempotent; reusing an ID with a different payload is rejected.

## Safety boundaries

- This implementation is in-memory only; process restart loses queue state.
- It is not a distributed queue and must not be used across multiple worker processes.
- Queue leasing is not equivalent to exactly-once execution. Worker side effects must remain idempotent.
- Department permissions, durable transactional storage, worker deployment, and end-to-end risk/approval integration are separate gates.
- Agent findings remain advisory. The deterministic Risk Guardian and explicit human approval gate remain mandatory.
- No broker credentials, broker orders, live execution, or autonomous live-trading permission are introduced.

## Validation coverage

The contract tests exercise version rejection, provenance bounds, timezone-aware expiry, and finite JSON payload validation. The queue tests use a deterministic clock to cover retries and lease fencing.

## Next production gates

1. Replace the in-memory queue with a durable transactional backend (PostgreSQL or a managed queue) using atomic claim/lease updates.
2. Enforce department-scoped read/write permissions and worker identity.
3. Add an outbox/inbox pattern, idempotency keys, dead-letter handling, and restart/reconciliation tests.
4. Wire only the first vertical slice: Market Intelligence -> Quant Research -> Risk Guardian -> explicit YES/NO -> paper simulator.
5. Verify end-to-end traceability from source references to findings, risk decision, approval, paper order, and audit event.
