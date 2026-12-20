# Department Task API V1

This API exposes the bounded, advisory-only department task workflow over the existing authenticated FastAPI service.

## Enabled department

All 20 departments are defined in `department_registry.py`, with a stable ID, accountable owner, input/output data scopes, dependencies and capability permissions. All 20 departments are enabled in the master registry for task intake and build coordination. Five orchestrators are registered in the API (`core-research`, `market-intelligence`, `technical-analysis`, `fundamental-analysis` and `quantitative-research`); however, the queue worker identity is deliberately restricted to `core-research`. Registration is not the same as an independently deployed, continuously running specialist service. The 500 catalogue roles are not 500 running workers.

## Authentication

The paper API and ordinary research/task endpoints use the application bearer token:

```http
Authorization: Bearer <AKHAND_API_TOKEN>
```

The privileged `POST /v1/departments/dispatch-next` endpoint is different: it does **not** accept the application token. It requires a short-lived signed workload credential whose principal is exactly `department-worker`. Configure the verifier on the API host with:

- `AKHAND_DEPARTMENT_WORKER_KEY_ID`: active key identifier.
- `AKHAND_DEPARTMENT_WORKER_KEY_HEX`: at least 32 random secret bytes encoded as hex.

The worker caller sends its externally issued credential as a Bearer token to the dispatch endpoint. Issue it with the matching `WorkloadCredentialManager` key and principal ID `department-worker`; do not put the signing key in the caller or mobile app. The credential expires after five minutes by default. Rotate by deploying a new key ID and matching verifier/issuer configuration, then retire the old key after outstanding credentials expire. Revocations are persisted in `department_worker_revocations.db`. Authentication success/denial events are written to the existing hash-chained `audit.jsonl` log with principal, credential ID (when verified), key ID and denial reason; raw credentials and signing keys are never logged.

If the worker verifier key is not configured, dispatch fails closed with HTTP 503. Missing/invalid/expired/revoked credentials return HTTP 401; a valid credential for another principal returns HTTP 403. Keep all keys and credentials in server-side secret storage; never commit them. HMAC is a shared-secret deployment mechanism, not a replacement for managed KMS custody or mTLS in production.

## Submit a task

```http
POST /v1/departments/tasks
Content-Type: application/json
```

Example:

```json
{
  "department_id": "core-research",
  "task_id": "research-2026-001",
  "correlation_id": "request-2026-001",
  "schema_version": "1.0",
  "source_refs": ["licensed-feed:quote-batch-123"],
  "created_at": "2026-12-20T10:00:00Z",
  "expires_at": "2026-12-20T10:05:00Z",
  "status": "queued",
  "payload": {
    "objective": "Assess the NIFTY market regime",
    "instrument": "NIFTY",
    "context": {
      "bars": [],
      "data_problems": ["example: replace with validated market data"]
    }
  }
}
```

The accepted payload keys are `objective`, optional `instrument` and optional `context`. The current research agents may need typed bars, flow features and a risk request in `context`; absent evidence produces abstention/veto rather than a trade signal. Unknown and disabled department IDs and expired tasks are rejected. Submission and status reads are checked against the registry's task permissions; dispatch independently requires the department's `task.dispatch` capability. Repeating the exact same task ID and body is idempotent; reusing an ID with different content returns HTTP 409.

## Read task status

```http
GET /v1/departments/tasks/{task_id}
```

Returns lifecycle state, attempts, timestamps, correlation ID, any persisted advisory dispatch result and the last error where present. Unknown task IDs return HTTP 404.

## Dispatch one queued task

```http
POST /v1/departments/dispatch-next
Content-Type: application/json

{"lease_seconds": 30, "max_attempts": 3}
```

Both fields are optional and bounded by server-side validation. This is a synchronous, manually invoked dispatch endpoint; no background worker is started by this API. Empty queue returns `{"state":"idle"}`.

## Response codes

- `200`: task accepted, existing identical task acknowledged, task status returned, or dispatch completed/queue idle.
- `401`: missing or invalid bearer token.
- `404`: task ID is unknown.
- `409`: task ID was reused with different content or a durable-state conflict occurred.
- `422`: malformed envelope, unsupported department, or already-expired task.

## Safety and operating limits

- Task submission and dispatch are authenticated.
- All 20 departments are enabled for task intake, but queue dispatch is least-privilege and currently limited to `core-research`. Tasks outside the worker's assigned departments remain queued. The router and API enforce registry permissions and fail closed for unauthorized departments.
- Department capability manifests cannot grant live broker order placement/modification/cancellation, live execution, trade approval, risk override or kill-switch disable permissions.
- Agent findings are advisory only. This endpoint cannot create proposals, approve trades, place broker orders or bypass the paper risk gate.
- SQLite persists tasks in `department_tasks.db` beside the existing paper database; access is serialized across FastAPI worker threads.
- The queue is a single-database durable ledger, not a distributed broker. Lease fencing, expiry checks and worker heartbeat protect state writes. A continuously polling worker process is available as an optional separate process; it is not automatically started by the API.
- Queue delivery is at-least-once after lease expiry. Agent tasks should remain idempotent. If the heartbeat loses its lease, the worker does not overwrite the newer owner's state.
- CI and exact-head test verification are required before merge or deployment.


## Department registry and permission policy

The 20 stable department IDs are:

1. `core-research` — Central Super Brain
2. `market-intelligence`
3. `technical-analysis`
4. `fundamental-analysis`
5. `quantitative-research`
6. `options-intelligence`
7. `futures-commodities`
8. `order-flow-microstructure`
9. `strategy-generation`
10. `backtesting-simulation`
11. `risk-management`
12. `capital-allocation`
13. `execution-intelligence`
14. `ai-ml-deep-learning`
15. `probability-intelligence`
16. `market-cycle-intelligence`
17. `news-event-intelligence`
18. `data-engineering`
19. `audit-self-correction`
20. `security-governance`

Every manifest includes an accountable owner identifier, declared input scopes, declared output scopes, dependencies and a bounded capability set. At this milestone, input/output scopes are registry metadata for review and future adapter enforcement; they are not yet bound to authenticated data-provider principals. Default task capabilities are submit/read/dispatch/advisory-finding only. All 20 departments are enabled in the default registry for task intake/build coordination; tests may construct isolated registries to exercise other permission combinations. Explicitly forbidden capabilities include live broker order actions, live execution, trade approval, risk override and disabling the kill switch. Registry membership is not deployment or operational readiness.


## Workload identity and access-control milestone

The API now calls a separate authorization policy for three internal workload identities:

- `department-api`: submit and read tasks across the enabled department catalogue.
- `department-worker`: dispatch tasks for `core-research` only.
- `department-auditor`: read task status across the enabled department catalogue.

The policy checks principal activity, department assignment, registry enabled state and exact scope. A principal cannot gain access merely because a department is present in the catalogue. Forbidden live broker, trade approval, risk override and kill-switch bypass scopes are rejected at principal-manifest construction.

**Authentication boundary:** the dispatch endpoint now verifies a separate short-lived signed credential and binds it to `department-worker`; the application bearer token is not accepted there. Other API routes still use the application bearer token. This is service-to-service HMAC authentication only: it is not yet a verified Floot workload identity or authenticated human identity, and production KMS/mTLS key custody plus per-principal audit events remain outstanding.


## Department enablement policy

All 20 departments are enabled in the master registry for task intake, status visibility and build-workstream coordination. This does **not** mean all 20 execution services are implemented or running. The API workload identity can submit/read tasks across the enabled catalogue. Five orchestrators are registered, but the authenticated queue worker is restricted to `core-research` by its principal assignment. Tasks for other departments remain queued until a separately authorized worker identity and validated specialist service are provisioned. No department receives live broker execution authority.
