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
create a background health monitor. The HTTP readiness endpoint can verify
revision-bound Ed25519 test evidence, but no CI signing secret or evidence
artifact delivery is configured yet; therefore it currently sets
`tests_passed=false` for every department. Registration and ordinary CI green
checks are not silently promoted into validation evidence. Production health
requires a trusted runtime heartbeat source and authenticated identity
binding. No broker order permission is added by this readiness layer.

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

## Signed workload credentials

`department_credentials.WorkloadCredentialManager` issues short-lived HMAC-SHA256
credentials for a named workload principal. A credential carries only a
principal ID, audience, issue/not-before/expiry timestamps, unique credential
ID, and key ID. It does not carry departments or permissions; every operation
must still pass `DepartmentAccessController` authorization against the
department registry. The manager rejects malformed/tampered tokens, unknown or
retired keys, wrong audiences, expired/future credentials, and revoked IDs.

Key rotation is staged: add a new versioned key and make it active, allow old
credentials to expire or revoke them, then retire the old key. Revocation state
can use the included `SqliteCredentialRevocationStore`, which survives process
restarts on a shared host, or an injected durable revocation ledger. SQLite WAL
is a single-host ledger, not a multi-host distributed revocation service. Keys must be at least 256 bits and
must be loaded from a secret manager or protected environment, never committed
to the repository or shipped to a browser.

The scoped market-data adapter now requires a signed workload credential and
checks that its authenticated principal matches the requested department
principal before applying input-scope and provider-entitlement checks. Provider
entitlement verification remains a separate mandatory gate.

**Deployment limitation:** this is an HMAC shared-secret identity mechanism,
not asymmetric identity, mTLS, KMS/HSM custody, or a production secret
distribution system. It is not yet wired into the HTTP API's single bearer-token
authentication or deployed worker environment. Before production, provision
separate credentials per service, persist revocations, configure key rotation,
and use TLS/mTLS plus a managed secret store. No exchange or broker connection
is implied by these code changes.

## Department-scoped output publication

`department_output_access.ScopedDepartmentOutputAdapter` is the write-side
counterpart to the market-data ingress adapter. It verifies a signed,
short-lived workload credential, binds the token principal to the requested
principal ID, calls `DepartmentAccessController.authorize_output`, and only
then passes a bounded JSON payload to the configured sink. The department must
be enabled, the output scope must be declared in its registry entry, and the
principal must hold the exact `data.write:<output-scope>` permission.

`SqliteDepartmentOutputStore` provides a single-host durable output ledger.
Its primary key is department + output scope + record ID. An identical retry
is idempotent; a replay with different content is rejected. Stored records
retain principal ID, credential ID, and timestamp for audit. Non-finite JSON
numbers, empty payloads, oversized payloads, naive timestamps, missing or
revoked credentials, cross-department principals, and undeclared output scopes
fail closed before storage.

This store is a local SQLite ledger, not a multi-host database or an event
stream. Production should place the same authorization adapter in front of the
approved durable sink, add retention and audit export controls, and provision
credentials from a managed secret system. This implementation does not grant
broker order permissions or make any trading decision.

## Atomic result publication in the worker path

The department router can now be configured with a
`ScopedDepartmentOutputAdapter`, a short-lived signed workload credential,
and an explicit output-scope map. When configured, a successful orchestrator
result is first authenticated and authorized for its exact department output
scope. The task store then commits the output ledger row and the task's
`completed` result in one SQLite `BEGIN IMMEDIATE` transaction.

The atomic commit rechecks the task's department, running state, fencing
attempt number, live lease deadline, and envelope expiry. The output record ID
must equal the task ID. A stale worker cannot publish after lease expiry or
after a newer worker has acquired the task. Output and task completion either
commit together or roll back together. The output row records the principal,
credential ID, scope, payload and timestamp for audit. A read-only
`get_department_output` store method exposes committed rows to internal
auditors.

The production API factory (`from_env`) and standalone worker bootstrap now
require an externally issued `department-data-core-research` credential and
a verifier key supplied through protected environment variables:
`AKHAND_DEPARTMENT_CREDENTIAL_KEY_ID`,
`AKHAND_DEPARTMENT_CREDENTIAL_KEY_HEX` (at least 32 bytes, hex encoded),
and `AKHAND_DEPARTMENT_WORKLOAD_CREDENTIAL`. The application does not create
or self-issue production credentials. The configured credential is checked at
startup and on each output publication; expired or revoked credentials fail
closed. The external identity issuer must refresh the short-lived credential
and restart/reload the service before expiry. A future refresh-provider
integration is still required for uninterrupted long-running service.

The lower-level `create_app` and router constructors retain optional
authorization injection for isolated tests and local fixtures. Production
entrypoints use the strict bootstrap above. This is still a single-host SQLite
commit boundary, not a multi-host distributed transaction or broker execution
path. The worker remains advisory-only and has no order-placement permissions.


## Signed, revision-bound validation evidence

The readiness HTTP endpoint sets `tests_passed=true` only when it verifies
an Ed25519-signed validation record for that department and the exact deployed
40-character Git commit SHA. The runtime verifier receives public keys only;
it never receives the CI private signing key.

Runtime configuration (all four values are required for any validation pass):

- `AKHAND_DEPARTMENT_VALIDATION_EVIDENCE_PATH`: path to a JSON file containing
  an array of signed validation records.
- `AKHAND_DEPARTMENT_VALIDATION_KEY_ID`: trusted CI issuer key identifier.
- `AKHAND_DEPARTMENT_VALIDATION_PUBLIC_KEY_HEX`: 32-byte Ed25519 public key in hex.
- `AKHAND_IMPLEMENTATION_REVISION`: exact deployed 40-character commit SHA.

Each record contains exactly these signed claims: `department_id`,
`implementation_revision`, `test_suite_id`, `result` (must be `passed`),
`issued_at`, `expires_at`, and `key_id`, plus a base64url `signature`.
The signature is Ed25519 over UTF-8 canonical JSON (sorted keys, compact
separators) of the claims without the signature field. In addition, the
`test_suite_id` must match the department-specific allowlist in
`department_validation.DEPARTMENT_VALIDATION_SUITES`; currently only
`core-research` is authorized for `python-ci-3.11-3.13-crewai`. Adding another
department requires a dedicated implemented orchestrator, dedicated CI test
suite, and an explicit allowlist update. A green generic repository suite does
not certify all 20 departments. Records are rejected if
the signature/key is unknown, the department is not registered, the revision
does not match the runtime, timestamps are naive/future/expired, evidence is
older than 24 hours, or its validity window exceeds 24 hours. Duplicate
department records invalidate the evidence file. Missing or invalid
configuration yields no passed departments.

The `sign_validation_evidence` helper and private-key derivation helper are
for a trusted issuer in a protected CI environment only. Keep the raw 32-byte
Ed25519 private key in GitHub Actions Secrets; only the corresponding public
key belongs in the readiness API runtime.

To create a new local keypair, run `python scripts/generate_validation_keypair.py`.
It writes an owner-only private-key file and a separate public-key file without
printing the private key. The default filenames are ignored by Git. Copy the
private file's hex value into the protected environment secret and the public
file's hex value into the readiness API's public-key configuration. Back up
the private key securely; losing it requires a planned key rotation. The workflow includes a conditional
attestation job that runs only on pushes to `main`, and only after the Python
3.11, Python 3.13, and CrewAI jobs succeed. Configure the GitHub Environment `validation-signing` with required reviewer
protection, environment secret `AKHAND_VALIDATION_PRIVATE_KEY_HEX`, and
environment variable `AKHAND_VALIDATION_KEY_ID` to enable it. If either is
absent, the job reports
that signing is not configured and produces no artifact. When enabled, it
uploads a six-hour evidence file as a one-day GitHub Actions artifact. The
artifact still needs a controlled deployment step to place it at
`AKHAND_DEPARTMENT_VALIDATION_EVIDENCE_PATH` and configure
`AKHAND_DEPARTMENT_VALIDATION_PUBLIC_KEY_HEX`,
`AKHAND_DEPARTMENT_VALIDATION_KEY_ID`, and
`AKHAND_IMPLEMENTATION_REVISION` in the readiness API environment. That
runtime delivery step is not automated yet. Green PR checks do not themselves
make readiness operational; until the protected-main signing configuration
and runtime evidence delivery are enabled, `tests_passed` remains false.
Rotate keys by adding a new key ID and public key, switching the CI issuer to
the new private key, then retiring the old public key after existing evidence
expires.
