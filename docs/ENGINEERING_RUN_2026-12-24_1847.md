# Engineering checkpoint — 2026-12-24 18:47 IST

## Repository and PR state

- Default branch: `main`, observed commit `834c564aa7eb2eef394357f808e52e5f7d4abe38`.
- PR #76 remains Draft/open and unmerged. Current head: `f2b14183458cd3acd12bc1e7088f8924aa6d5d18`; base: `main`.
- PR #99 remains Draft/open and unmerged. Current head: `45ac2ce802b1a78e9324a83a449d8e107a78e5c3`.
- PR #98 remains open and non-draft; do not treat the 500-role registry as 500 active agents or transplant its broad branch wholesale.

## PR #76 exact-head CI evidence

Two different workflow events ran against the same PR head `f2b14183458cd3acd12bc1e7088f8924aa6d5d18`:

- Push run #2003, ID `51583629400`: **failed**. Python 3.11 and 3.13 passed installation and Ruff, then pytest collection failed because `akhand_arth.execution_state_snapshot` was absent from the pushed branch. CrewAI adapter passed.
- Pull Request run #2004, ID `51583634159`: **all three jobs passed**. Python 3.11 and 3.13 completed Ruff and the configured pytest command with the 90% coverage gate; CrewAI adapter passed.

The difference is material: the PR workflow's merge ref includes the current base branch dependency, while the branch's standalone push workflow checks out the head branch and cannot import that dependency. The passing PR merge-ref run is useful validation, but does not make the branch independently buildable. Preserve both results; do not describe the head branch as push-CI green.

## Branch ancestry

Comparison of current main `834c564aa7eb2eef394357f808e52e5f7d4abe38` against PR #76 head:

- Status: diverged.
- Ahead: 9 commits.
- Behind: 2 commits.
- Merge base: `d21b93b9103a6aafa2ef53fe01c6a68274ae44cc`.

Changed paths in PR #76 are exactly:
- `config/costs.example.json`
- `docs/COST_AWARE_POSITION_SIZING.md`
- `src/akhand_arth/costs.py`
- `src/akhand_arth/position_sizing.py`
- `tests/test_position_sizing.py`
- `tests/test_sqlite_execution_state_provider.py`

Do not force-update the existing branch, duplicate SQLite modules, remove tests or weaken assertions. A clean main-based port must preserve the six-path patch while retaining the canonical mainline SQLite safety files.

## Cost-aware sizing test increment

Commit `f2b14183458cd3acd12bc1e7088f8924aa6d5d18` adds:
- `test_future_dated_cost_schedule_is_rejected`
- `test_negative_cost_schedule_age_limit_is_rejected`

The PR merge-ref CI run #2004 validates these tests as part of its passing pytest command. Exact test totals and coverage percentage were not exposed in the retrieved job-step metadata.

## Outstanding

1. Reconcile PR #76 onto a clean current-main-based branch so standalone push CI also passes; inspect all six file diffs before writing.
2. Investigate remaining SQLite ResourceWarnings without suppressing warnings.
3. Extract only the 500-role registry/schema/validators into a small main-based branch with disabled-by-default runtime permissions and duplicate-ID tests.
4. Complete specialist provenance/conflict, independent Risk Guardian veto, hash-bound human YES/NO and immutable audit end-to-end tests.
5. Keep strategy results separate from paper validation; point-in-time universe data and licensed historical options/MCX data remain outstanding.

## Safety

- ₹20,00,000 simulated paper capital only.
- Planned per-trade maximum risk 0.5% including estimated costs; not a realized-loss guarantee.
- Missing, stale or unauthorized data fail closed.
- Every paper proposal requires explicit human YES/NO, independent Risk Guardian veto, margin/liquidity checks, kill switch and audit trail.
- No live broker orders, deployment, publishing, paid subscriptions, billing/account/credential changes or PR merge.
- No SEBI or broker compliance approval is implied.
