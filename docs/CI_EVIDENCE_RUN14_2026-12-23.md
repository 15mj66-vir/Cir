# Akhand Arth Param AI — CI Evidence Run 14

Date: 2026-12-23 (Asia/Kolkata)

## Exact-head validation

Commit: `a07742e8509852166ab0a6b7eb733fa07dec79be`

- Push workflow #1956, run ID `51342042410`: completed successfully.
- Pull Request workflow #1957, run ID `51342050200`: completed successfully.
- Each workflow has three successful jobs: Python 3.11, Python 3.13 and CrewAI.
- Both Python jobs completed Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`.
- CrewAI completed `pytest tests/test_crewai_adapter.py -rs`.
- Job metadata confirms command success; it does not expose exact pytest pass/skip totals or coverage percentages. Do not infer them.

## Branch relationship audit

Repository: `15mj66-vir/Cir`; main base observed: `834c564aa7eb2eef394357f808e52e5f7d4abe38`.

- PR #87 head `3f7f00408b72993d55a958e4e10ccf86abed08ea` compared with PR #78 head `f848369b04ef97e7a42d25fa356a1a31b877d93a`: 15 commits ahead, 0 behind. Changed paths include Research API, research pipeline, SQLite task queue and their tests. This confirms #87 is stacked directly on the inspected #78 head; it does not prove either is integrated into main.
- PR #89 head `d099a6b047107a101e7195db7c39137a34299293` compared with current main: diverged, 239 commits ahead and 7 behind; merge base `125092d616d89099cc13c6a9c88b035b65da6d7c`. It is not a simple additive child of current main. Do not cherry-pick or transplant its broad source changes without a targeted diff and regression plan.
- Keep shared artifact-store identity/correlation tests distinct from stale-evidence, directional-veto and idempotent-handoff tests.
- No PR was merged, retargeted or closed in this run.

## Evidence classification

- Documentation CI tested: exact commit `a07742e...`, Push #1956 and PR #1957, all six jobs successful.
- Research Guardian: branch regression evidence exists; mainline integration is not established.
- SQLite connection closure: PR #91 still requires exact-head success/exception/cancellation verification and warning analysis.
- GM-ISB: branch CI is not paper validation or profitability evidence.
- Sustained paper validation: not established.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Planned risk ceiling 0.5% per trade including estimated costs; not a realized-loss guarantee.
- Missing, stale or unauthorized data fails closed.
- Every paper proposal requires explicit human YES/NO, independent Risk Guardian veto, kill switch, margin/liquidity checks and audit trail.
- No live broker orders, credentials, account changes, paid subscriptions, billing changes, publishing or deployment.
- 500 logical specialist roles are staged, not all active and not 500 distinct foundation models.
- No SEBI or broker compliance approval is implied.
