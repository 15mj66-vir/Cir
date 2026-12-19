# Department readiness and runtime health

All 20 canonical departments are enabled in the master registry for task intake
and build coordination. Registry enablement is not proof that a department is
implemented, deployed, healthy, or ready to process tasks.

`akhand_arth.department_readiness.build_department_readiness_report` creates
an evidence-based snapshot for all 20 departments. Missing evidence fails closed.
A department is reported as `operational` only when all of these are true:

1. The registry entry is enabled.
2. Implementation state is `implemented`.
3. An orchestrator is registered.
4. Input and output data scopes are independently verified.
5. Validation tests have passed.
6. Runtime health is healthy and a recent heartbeat is present.

The heartbeat freshness window defaults to 60 seconds and is configurable.
Other states expose the first unmet gate as a blocker: implementation pending,
orchestrator pending, permissions pending, validation pending, health
unverified, heartbeat stale, degraded, or unavailable.

The report is an evaluation of evidence supplied by the caller; it does not
probe a deployment, authenticate a workload, verify vendor entitlements, or
create a background health monitor. Production health requires a trusted
runtime heartbeat source and authenticated identity binding. No broker order
permission is added by this readiness layer.

## Read-only API

Authenticated callers can read the snapshot at `GET /v1/departments/readiness`.
The endpoint uses the read-only `department-auditor` policy principal and
returns all 20 enabled departments. It does not expose task mutation or
dispatch operations.

The worker now persists a liveness heartbeat in the shared SQLite task database
while polling, refreshes liveness during long task dispatches, marks dispatch
errors as degraded, and records a stopped state on graceful shutdown. The API reads
that ledger and reports the heartbeat for departments served by registered
orchestrators. The current repository state does not imply that a production
worker is deployed or running. Input/output scope verification also remains
pending, so a healthy heartbeat alone can never make a department operational.
The other 19 departments remain implementation-pending. The endpoint is a
runtime snapshot of the shared ledger, not an external infrastructure probe.

## Department-scoped market-data ingress

`department_identity.DepartmentAccessController.authorize_input` enforces
three independent conditions: the department is enabled, the requested input
scope is declared in that department's registry entry, and the principal has
the exact `data.read:<input-scope>` permission. Default data principals are
isolated per department; the general API and worker principals do not inherit
these data scopes. `authorize_output` similarly requires an exact declared
output scope and `data.write:<output-scope>` permission before a department
may publish a result.

`department_data_access.ScopedMarketDataAdapter` adds event-type validation
and requires an entitlement grant matching the principal, department, input
scope, provider source, venue, and instrument. The grant must be currently
valid; the event must declare entitled exchange/vendor provenance. The adapter
requires an injected provider-specific `EntitlementVerifier`. If none is
configured, or verification fails, the event is rejected. Unsupported event
scope mappings also fail closed.

This is an enforcement boundary for future provider adapters, not a claim that
NSE, BSE, MCX, Dhan, or another provider is connected. A provider-specific
cryptographic/licensing verifier and trusted grant provisioning still need to
be implemented and configured before any real feed is accepted. The boolean
`metadata.entitled` alone is never treated as sufficient proof.
