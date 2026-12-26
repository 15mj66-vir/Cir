# Paper System End-to-End Validation V1

## Purpose

The validator inspects the evidence produced by the paper-trading modules and
returns a deterministic PASS or BLOCKED result. It is an evidence validator,
not an orchestrator: it does not fetch prices, run a broker, approve trades,
change positions, or submit orders.

## Checks performed

1. Historical readiness, converged analytics, primary allocation gate and
   independent Risk Guardian approval.
2. Exact request-to-receipt binding, unused paper-only receipt and explicit YES.
3. FIFO cash and position accounting reconciliation.
4. Paper risk dashboard integrity and both risk-gate states.
5. Continuous monitor health; the report must be HEALTHY for an overall PASS.
6. Kill-switch alignment: a BLOCKED monitor must have a BLOCKED kill switch.
   A previously latched BLOCKED switch is permitted to remain blocked after
   monitor recovery until the separate explicit recovery process is completed.
7. Audit hash-chain verification and exact proposal-to-approval event linkage.
8. Optional performance metric structural and finite-value checks.

## Result semantics

- `PASS`: every critical check passed.
- `BLOCKED`: one or more checks failed; new paper risk must not be inferred safe.
- Every check is returned individually with a name, boolean result and detail.
- Accounting and audit event counts are included for evidence traceability.

## Usage

Call `validate_paper_system(...)` with the current proposal, matching approval
request and receipt, accounting ledger, kill-switch controller, audit trail,
risk dashboard and monitor report. A performance report may also be supplied.

The validator does not prove historical data is accurate by itself; it verifies
that the upstream readiness and allocation gates report success. Likewise,
it does not establish that a simulated fill was a real market execution.

## Safety

Paper-only. No broker APIs, credentials, live order endpoints, automatic trade
approval or automatic position closure are used. A PASS is a software evidence
result, not a profit guarantee, live-trading authorization or certification of
market-data accuracy.

## Automated integration runner

The dedicated GitHub Actions workflow
`.github/workflows/paper-integration.yml` runs on pushes to development
branches and pull requests targeting the configured integration branches.
It installs the project with development dependencies, lints the validator,
audit linkage and integration test, then executes the paper subsystem test
suite with a JUnit XML report uploaded as a workflow artifact.

A workflow run must complete successfully before the integration suite can
be described as passing. The workflow is configured here; its actual result
is reported separately from source-level changes.
