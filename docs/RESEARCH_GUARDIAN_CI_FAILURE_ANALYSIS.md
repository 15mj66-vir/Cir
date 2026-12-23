# Research Guardian PR #78 — exact-head failure analysis

Checked on 2026-12-23 from GitHub Actions run #1765 (ID 50733902784), head
`f848369b04ef97e7a42d25fa356a1a31b877d93a`.

## Verified results

- Python 3.11: Ruff passed; pytest failed with 2 test failures, 425 passed,
  1 skipped, total coverage 93.92%.
- Python 3.13: Ruff passed; pytest failed with the same 2 test failures,
  425 passed, 1 skipped, total coverage 93.92%.
- CrewAI adapter job: passed.
- The 90% coverage gate was met. The failure is not a coverage shortfall.
- Python 3.13 reported 1,363 warnings in the pytest summary, including
  repeated unclosed SQLite database ResourceWarnings. Python 3.11 reported
  1 warning in its summary.

## Two actual failing assertions

1. `tests/test_research_api.py::test_worker_health_reports_injected_supervisor_lifecycle_and_rejects_mismatch`
   expected the correlation endpoint to report `complete is True`, but it
   returned false after the supervisor processed the three department tasks.
2. `tests/test_research_pipeline.py::test_pipeline_rechecks_market_freshness_at_risk_stage`
   expected the risk artifact decision to be `veto`, but the implementation
   returned `review_required` after the injected clock advanced by 60 minutes.

These are behavior/integration failures, not coverage-gate failures. Do not
weaken either assertion or lower the coverage threshold. The first requires
tracing the supervisor's artifact-store/API wiring and lifecycle snapshot.
The second requires tracing the risk freshness calculation and the policy
that maps stale evidence to a veto.

## Related evidence and boundaries

- PR #78 remains open/Draft; its exact-head run is red.
- PR #87's successful directional regression run is a separate stacked branch
  and does not repair these failures.
- PR #89 contains a later shared ResearchArtifactStore injection/persistence
  correction; verify dependency ancestry before porting it. Avoid duplicating
  the fix or overwriting work on PR #78.
- PR #91's SQLite explicit-close change is separately CI-tested, but warning
  reduction and cancellation-specific closure still require exact evidence.

## Next bounded engineering action

Inspect PR #78's current base/head ancestry against PR #89 and the exact
failing source paths. Port only a minimal compatible correction with regression
coverage, then rerun Python 3.11, Python 3.13 and CrewAI on the exact updated
head. Preserve the 90% coverage gate.

## Safety

Research pipeline remains advisory and paper-only. Stale or missing market
evidence must fail closed. Every paper proposal requires explicit human YES/NO
and independent Risk Guardian veto. No broker order placement or live trading
is authorized. No paper validation, live-feed entitlement or profitability
claim is made by this analysis.
