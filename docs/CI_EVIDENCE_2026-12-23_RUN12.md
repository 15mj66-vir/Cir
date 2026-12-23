# Exact-head CI evidence — 2026-12-23 (run 12)

This record is additive. It does not change runtime code, merge any PR, or authorize broker execution.

## PR #97 — engineering ledger

- PR: https://github.com/15mj66-vir/Cir/pull/97
- State at inspection: open, Draft, base `main`, mergeable=true.
- Exact head: `1d1655143c278d5cc164794379d8cf51c4dfc853`.
- Push workflow #1944, run ID `51274194865`: success.
- Pull Request workflow #1945, run ID `51274201106`: success.
- Both runs contain three successful jobs: Python 3.11, Python 3.13, and CrewAI.
- Both Python jobs completed Ruff and pytest with the configured 90% coverage gate. CrewAI adapter test passed.
- The workflow job summaries did not expose test counts or exact coverage for this head; do not infer them.

## PR #96 — GM-ISB selective mainline port

- PR: https://github.com/15mj66-vir/Cir/pull/96
- State at inspection: open, Draft, base `main`, mergeable=true.
- Exact head: `d9568ea814f242aec0612dc77819d7897bd03013`.
- Push workflow #1925, run ID `51196554637`: success.
- Pull Request workflow #1926, run ID `51196569881`: success.
- Both runs contain three successful jobs: Python 3.11, Python 3.13, and CrewAI.
- Push-run job logs confirm:
  - Python 3.11: Ruff passed; 307 passed, 1 skipped; 90.14% total coverage.
  - Python 3.13: Ruff passed; 307 passed, 1 skipped; 90.14% total coverage.
  - CrewAI adapter job: passed.
- PR #96 contains seven paths: `docs/BUILD_STATUS.md`, `docs/GM_ISB_001.md`, `pyproject.toml`, `src/akhand_arth/backtest.py`, `src/akhand_arth/gm_isb.py`, `tests/test_backtest.py`, and `tests/test_gm_isb.py`.
- This is CI evidence, not paper validation, representative licensed-data validation, profitability evidence, or approval to merge.

## Research Guardian dependency boundary

- PR #78 remains open/Draft on head `f848369b04ef97e7a42d25fa356a1a31b877d93a`; its recorded run #1765 has two behavioral test failures despite 93.92% coverage.
- PR #87 is a stacked branch with a successful Push run, but is not mainline integration.
- PR #89 contains shared ResearchArtifactStore injection and persistence regression work. Its ancestry must be reconciled before any patch is ported; avoid duplicate fixes.
- Do not treat PR #96 or #97 CI as evidence that PR #78 is fixed.

## Safety and release status

- Simulated capital only: ₹20,00,000.
- Planned maximum risk: 0.5% per trade including estimated costs; not a guarantee of realized loss.
- Missing, stale or unauthorized market data must fail closed.
- Every paper proposal requires explicit human YES/NO, independent Risk Guardian veto, kill switch, margin/liquidity checks, and audit trail.
- No live trading, broker order placement, credentials, billing changes, paid subscriptions, publishing, deployment, or PR merge.
- 500 logical specialist roles remain a staged target, not 500 active agents or distinct foundation models.
- No SEBI or broker compliance approval is implied.
