# Engineering Error-Prevention and Release-Gate Policy

**Applies to:** Akhand Artha / Akhand Arth Param AI, the existing Super Hub and this repository.
**Status:** Mandatory engineering control. This policy does not claim that external integrations or production capabilities are already active.

## 1. Non-negotiable rules

1. Never report a capability as implemented, integrated, tested, verified or production-ready without the evidence defined in the Master Scope & Sequence.
2. Never infer a successful CI run from a commit, a local test, a previous run or a different branch. Record the exact commit SHA, workflow run, conclusion and test matrix.
3. Never merge a draft PR, a PR with unresolved blocking findings, a failing/unknown required check, or a PR whose base/head relationship has not been checked.
4. Never modify the main branch directly for feature work. Work in a named branch, preserve the base SHA, and submit a reviewable PR.
5. Never weaken or delete a failing test merely to obtain green CI. Fix the cause, add a regression test, and retain the evidence.
6. Never represent synthetic fixtures, index proxies, partial depth, inferred institutional activity or unlicensed data as live exchange observations.
7. Missing, stale, contradictory, malformed, unauthorised or unpriced inputs fail closed. No default-zero substitution for a required risk, cost, data-quality or approval field.
8. Agent/LLM outputs are advisory only. They cannot bypass deterministic risk controls, kill switches, broker reconciliation or human approval.
9. The planned per-trade risk ceiling remains 0.5% including estimated costs. It is not a guarantee on realised loss. Do not introduce 2% or 5% risk modes.
10. No live trading, broker order, secret, paid service, production deployment, PR merge or destructive action without its required explicit authorization.

## 2. Definition of done and evidence ledger

Every work item must have a stable ID and record:
- Requirement and source/provenance.
- Branch, base SHA, head SHA and changed paths.
- Owner/reviewer and dependency links.
- Exact tests and commands run.
- CI workflow/run URL, commit SHA, matrix and final conclusion.
- Security/dependency scan result where applicable.
- Known limitations, rollback path and next action.

Use these states precisely:
- **Proposed:** described, no implementation evidence.
- **Implemented:** code exists in the identified commit.
- **Tested:** named automated/manual tests passed against that commit.
- **Integrated:** authenticated end-to-end interaction passed in the target runtime.
- **Verified:** independent review and repeatable evidence passed.
- **Production-ready:** security, operations, monitoring, recovery, compliance and release gates passed.

If evidence is absent, status is **not verified**, not assumed complete.

## 3. Mandatory change workflow

1. Read the canonical scope, architecture, relevant code and prior failure history before changing anything.
2. State the defect as a reproducible failing case. Identify impact, severity and affected contracts.
3. Add a regression test first where practical. The test must fail on the defective behavior and pass only after the fix.
4. Implement the smallest compatible correction. Do not create a parallel application or duplicate service.
5. Run formatting/lint, unit, integration, numerical/boundary, security and relevant regression tests.
6. Inspect the complete diff for unintended changes, secrets, generated files, scope drift and weakened tests.
7. Update the evidence ledger, build status and docs in the same change.
8. Open a PR with explicit acceptance criteria. Keep it draft until required checks and review are complete.
9. After merge, verify the merge commit and rerun required checks on the resulting main SHA. Do not assume pre-merge green means post-merge green.

## 4. Required prevention gates

### Code and contract gates
- Ruff and the complete pytest suite.
- Coverage floor: 90% for the package; exclusions must be justified and reviewed.
- Supported Python versions: 3.11 and 3.13.
- Typed boundary validation, finite-number checks, Decimal for money, explicit units and timezone-aware timestamps.
- Tests for zero, negative, missing, NaN, infinity, overflow, duplicate, stale, timeout, partial failure and concurrency cases where relevant.
- Backward-compatibility tests for shared contracts and versioned payloads.

### Trading safety gates
- Risk sizing rejects missing/invalid entry, stop, multiplier, costs, lot/tick rules and capital.
- Costs scale with quantity; rounding is conservative; planned total risk including costs is at or below 0.5%.
- Stop direction and instrument lot/tick constraints are validated.
- Approval is cryptographically/immutably bound to proposal content and expiry; changed proposal requires new approval.
- Idempotency, partial fills, rejects, timeouts, reconnect and broker reconciliation are tested before any broker adapter is enabled.
- Kill switch blocks new orders and requires confirmed cancellation/reconciliation; it must not claim a close succeeded without broker confirmation.
- No live execution path is enabled by CI or by a passing unit test.

### Data and research gates
- Every market datum carries source, instrument, venue, event timestamp, receive timestamp, sequence/provenance and quality state.
- Freshness, entitlement, missingness, duplicates, sequence gaps and clock anomalies are explicit gates.
- Synthetic and historical data are labelled and cannot satisfy a live-connectivity check.
- Backtests enforce point-in-time inputs, completed-bar semantics, no look-ahead/repainting, realistic costs and reproducible configuration.
- Strategy promotion requires walk-forward and untouched out-of-sample evidence, regime robustness, multiple-testing correction and paper-forward validation.
- A strategy with no demonstrated edge remains research-only; a negative result must not be hidden or overwritten.

### Agent and provider gates
- Unique agent identity and role IDs; registry generation checks duplicates and alias collisions.
- Agent failure/timeout is isolated and visible; quorum does not imply correctness or trade authorization.
- Conflicts are preserved, not silently averaged away.
- Provider calls have bounded timeout/concurrency, allowlisted HTTPS destinations, secret-safe errors, budget reservations/settlement and circuit-breaker tests.
- Multi-worker budget and breaker state must use atomic shared persistence before multi-worker deployment.
- No self-modifying code or automatic promotion of model-generated strategies into execution.

## 5. CI failure and incident prevention

For every failed check:
1. Capture the failing commit, workflow run, job, step and full error.
2. Classify it: product defect, test defect, environment/dependency issue, flaky test, configuration issue or external service failure.
3. Reproduce it on the same commit/environment.
4. Fix root cause; add or improve a regression test or CI assertion.
5. Rerun the exact failing check and the complete required suite.
6. Record first failure, correction commit and successful rerun. Never erase failure history.
7. If root cause is unknown, keep the gate blocked and mark the state unresolved.

A green result on one branch cannot clear a red or unknown result on another branch. A missing CI result is **unknown**, not green.

## 6. Architecture and integration gates

- Floot remains the primary user-facing application; do not create a second Super Hub.
- GitHub code is not proof of Floot deployment. Floot integration requires an authenticated end-to-end test with request/response evidence and runtime/version identification.
- Market-data and broker integration require real entitlement/credential verification in the approved environment; never expose credentials in source, logs or chat.
- Before multi-worker production, replace process-local coordination and ledgers with durable, atomic shared services and test race/failover behavior.
- Document data retention, privacy, access controls, backup/restore, disaster recovery, observability, incident runbooks and rollback.
- Regulatory, exchange, broker and market-data licensing approvals require documentary evidence.

## 7. Release checklist

A release is blocked unless all applicable boxes are satisfied:
- [ ] Scope and dependencies reviewed; no parallel app or duplicate contract.
- [ ] Regression test demonstrates the original defect is fixed.
- [ ] Full lint/test matrix passes on the exact PR head SHA.
- [ ] Coverage and security/dependency gates pass.
- [ ] Diff reviewed; no secrets or unrelated changes.
- [ ] Evidence ledger and build status updated.
- [ ] Independent review completed; blocking comments resolved.
- [ ] PR is not draft and mergeability/base SHA are confirmed.
- [ ] Explicit authorization obtained for any action requiring it.
- [ ] Post-merge checks pass on the resulting main SHA.

## 8. Known limitations

This policy and CI can prevent many repeatable repository-level errors, but cannot guarantee zero defects. GitHub branch protection/required-review settings must also be enabled in repository settings by an authorized maintainer; a workflow file alone cannot enforce those repository settings. Floot, broker, exchange feed, licensing and production runtime require separate verification.
