# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-23 (run 11 exact-head follow-up)

## Latest exact-head CI evidence

- PR #97 remains open and Draft; GitHub currently reports mergeable=true. No merge was performed.
- Exact head commit: 2ec6f43f021d4085007e5c52cf7393a933931cb7.
- Push workflow #1940 (run ID 51255455970) completed with conclusion=success.
- Pull Request workflow #1941 (run ID 51255460161) completed with conclusion=success.
- The connector returned the workflow-run summaries, not individual job/test/coverage details. Therefore the two workflows are recorded as successful, but no test count, coverage percentage or per-job result is inferred.
- GitHub Actions associates workflow runs with a head SHA and event; keep evidence tied to this exact commit. See https://docs.github.com/en/rest/actions/workflow-runs.

## Research Guardian failure analysis

- PR #78 remains open/Draft. Its reviewed patch adds deterministic non-retry handling, Risk Guardian freshness rechecking, directional conflict vetoes, stable downstream task idempotency and source-reference bounds.
- The known failing supervisor lifecycle test is not explained by the Research Guardian freshness logic alone. PR #89 separately changes `create_app` to accept an injected `ResearchArtifactStore` and updates the supervisor lifecycle test to pass the same store instance.
- PR #89's test patch also reopens the durable artifact database and checks that three department artifacts remain readable through a recreated API client. This is useful persistence evidence, but it is not distributed transaction or multi-host validation.
- Do not transplant PR #89's correction blindly into PR #78. First reconcile the actual PR base/head dependency chain and rerun the combined branch. Keep the two known failure classes separate: supervisor/API store identity and Risk Guardian stale-evidence decision.
- The Risk Guardian patch computes effective age as the market finding's existing data age plus elapsed time since the persisted market artifact timestamp. It validates timezone awareness and vetoes when age exceeds the configured maximum. Its integration behavior still needs exact-head passing CI and an end-to-end assertion.

## Evidence status

| Area | Current evidence | Remaining |
|---|---|---|
| PR #97 ledger | Exact-head Push #1940 and PR #1941 successful | Individual jobs and test metrics not returned |
| PR #78 Research Guardian | Source patch inspected; prior exact-head CI had two Python failures | Reconcile PR #89 dependency and rerun combined head |
| PR #89 shared artifact store | Source patch inspected; adds explicit shared-store injection and reopen persistence test | Exact current-head workflow and integration validation |
| SQLite PR #91 | Prior three-job CI success recorded | Quantify ResourceWarning reduction; test exception/cancellation closure |
| Risk Guardian | Freshness and directional veto source exists in PR #78/#87 | Verify independent veto through host pipeline and proposal lifecycle |

## Safety invariants

- Simulated capital only: ₹20,00,000.
- Planned maximum risk: 0.5% per trade including estimated costs; not a guarantee of realized loss.
- Missing, stale or unauthorized market data must fail closed.
- Every paper-trade proposal requires explicit human YES/NO.
- Independent Risk Guardian veto, kill switch, margin/liquidity checks and audit trail remain mandatory.
- No live trading, broker order placement, credentials, billing changes, paid subscriptions, publishing or deployment.
- Public/delayed data must not be represented as licensed live/tick/order-book data.
- 500 logical specialist roles are a staged architecture target, not 500 active agents or distinct foundation models.
- No SEBI or broker compliance approval is implied.
- Keep all implementation PRs Draft/Open; no merge without explicit user approval.

## Next engineering sequence

1. Reconcile PR #78 with PR #89's shared artifact-store injection and validate the combined dependency chain.
2. Rerun both Python versions and CrewAI on the exact combined head; inspect individual failing test output.
3. Add/retain regression assertions for stale evidence veto, directional conflict, API correlation completion and artifact-store identity.
4. Verify SQLite connections close on success, exception and cancellation without warning suppression.
5. Validate human YES/NO approval, immutable audit, replay protection, kill switch and risk veto end-to-end.
6. Continue market-data licensing/freshness, completed-bar strategy runtime, realistic costs, deterministic replay and unbiased OOS/walk-forward validation.

No runtime code was changed in this documentation increment. No PR was merged and no broker or live execution action occurred.


## Exact-head follow-up — 2026-12-23 12:45 IST

- PR #97 remains open/Draft, targets main, and is currently reported mergeable=true. No merge was performed.
- Current PR #97 head: `1cfe47151b5251792f32f4332757f06c31a55a28`.
- Exact-head Push run #1942 (ID 51263857193) succeeded; Pull Request run #1943 (ID 51263865113) succeeded.
- Both runs have three successful jobs: test (3.11), test (3.13), and crewai. Both Python jobs executed Ruff and the configured pytest command with `--cov-fail-under=90`; CrewAI executed `tests/test_crewai_adapter.py -rs`. Exact test counts and coverage percentages were not returned.
- PR #78 itself remains a separate older stacked head with its two recorded failures; do not label that PR green from another branch's result.
- PR #87's branch head `3f7f00408b72993d55a958e4e10ccf86abed08ea` has successful Push run #1858 (ID 50932935990). The PR description records 428 passed, 1 skipped and 93.97% coverage on Python 3.11 and 3.13, plus one CrewAI test. This branch is based on PR #78 and contains the shared-artifact lifecycle and directional-veto regression work; it is branch evidence, not mainline integration. A matching pull_request-event run for this SHA was not returned.
- PR #89 remains open/Draft on a separate dependency branch. Do not port its changes blindly: PR #87's successful branch already records the shared artifact-store lifecycle regression. Reconcile ancestry before any cherry-pick or duplicate patch.
- No runtime source changed in this increment. No PR was merged; no broker orders or live trading were enabled.


## Exact-head CI follow-up — 2026-12-23 14:47 IST

- Ledger branch: `chatgpt/ledger-reconcile-ci-2026-12-23`.
- Exact head: `4aecd341c7f2063a19cc6a14d9905231a2dcb891`.
- Push workflow #1946 (run ID 51285462793): completed successfully.
- Pull Request workflow #1947 (run ID 51285476724): completed successfully.
- Both runs contain three successful jobs: Python 3.11, Python 3.13, and CrewAI.
- Both Python jobs ran Ruff and `pytest --cov=akhand_arth --cov-report=term-missing --cov-fail-under=90`; the CrewAI job ran `tests/test_crewai_adapter.py -rs`.
- The workflow/job summaries confirm success, but this inspection did not retrieve pytest's exact pass/skip counts or coverage percentage. Do not infer them.
- This exact-head CI supersedes the earlier "new commit CI pending" note for commit `4aecd341...`. It does not validate any later commit.
- Main remains at `834c564aa7eb2eef394357f808e52e5f7d4abe38` in the latest recent-commit query. PR #97 and the implementation PRs remain open/Draft; no merge was performed.
- No runtime code, broker integration, live data entitlement, paper execution or profitability claim is added by this documentation update.

## Next bounded engineering actions

1. Reconcile PR #78/#87/#89 ancestry before changing Research Guardian source; preserve the successful stacked branch and do not duplicate its shared-store fix.
2. Retrieve the exact current heads and event-specific workflows for PR #78, #87 and #89; test the combined dependency on one branch before proposing integration.
3. Inspect Python 3.13 warning logs for PR #91 and add explicit success/exception/cancellation closure assertions where missing; do not suppress warnings.
4. Keep human approval, immutable audit, Risk Guardian veto and kill switch mandatory in any integration test.
5. Keep all trading validation paper-only with ₹20,00,000 simulated capital and planned risk <=0.5% including estimated costs.
