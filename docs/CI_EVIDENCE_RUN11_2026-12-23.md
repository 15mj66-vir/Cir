# Exact-head CI evidence — 2026-12-23 (run 11)

Repository: `15mj66-vir/Cir`

## Verified commit

- Commit: `78d2914ff71babbffcae3de5cd50533156b663bf`
- Message: `docs: reconcile exact-head CI and current repository checkpoint`
- Branch context: `chatgpt/ledger-reconcile-ci-2026-12-23`
- This is a documentation-only change; no trading runtime code was changed.

## Exact-head workflow results

Both event-specific workflow lookups for this exact SHA returned completed successful runs:

| Event | Run | Run ID | Conclusion |
|---|---:|---:|---|
| push | #1950 | 51306745292 | success |
| pull_request | #1951 | 51306753355 | success |

Each run returned three completed successful jobs:

- `test (3.11)`: Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90` succeeded.
- `test (3.13)`: Ruff and the same 90%-gated pytest command succeeded.
- `crewai`: `pytest tests/test_crewai_adapter.py -rs` succeeded.

The workflow job metadata confirms successful command steps. The connector did not return pytest pass/skip totals, exact coverage percentages, or full job logs. Do not infer those metrics.

## Repository evidence boundaries

- The latest recent-commit query on the default branch returned main at `834c564aa7eb2eef394357f808e52e5f7d4abe38` (Department 21 merge). Documentation commits on the ledger branch are not mainline changes.
- PR #97 remains reported open and Draft by the current PR search. Its PR body still names an older head; verify the live PR head separately before treating this evidence as its latest PR head.
- PR #78 remains an older stacked Research Guardian branch with two previously recorded behavioral failures.
- PR #87 has separate stacked-branch passing evidence; it is not proof of mainline integration.
- PR #89 contains shared ResearchArtifactStore injection and persistence regression work. Reconcile ancestry before transplanting code or creating duplicate implementations.
- PR #91's explicit SQLite connection-closing patch still needs exact current-head exception/cancellation verification and quantitative Python 3.13 ResourceWarning comparison.

## Next bounded work

1. Resolve the live PR #97 head versus the ledger-branch commit association before updating its PR description.
2. Reconcile PR #78/#87/#89 merge bases and preserve the shared-store implementation once.
3. Run combined Research Guardian API correlation, stale-evidence veto, directional-conflict veto and idempotency tests on one exact head.
4. Verify SQLite connection closure on normal completion, exception and cancellation without suppressing warnings.
5. Keep source implementation, unit-tested, integration-tested and paper-validated states separate.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Planned risk ceiling 0.5% per trade including estimated costs; this is not a guarantee against gaps, slippage, outages or execution failures.
- Missing, stale or unauthorized market data fails closed.
- Every paper proposal requires explicit human YES/NO and independent Risk Guardian veto.
- Preserve kill switch, margin/liquidity checks and audit trail.
- No live trading, broker order placement, credentials, account changes, billing changes, paid subscriptions, publishing or deployment.
- 500 logical specialist roles remain staged; do not claim 500 active agents or distinct foundation models.
- No SEBI or broker compliance approval is implied.
- Keep PRs Draft/open; do not merge without explicit user approval.
