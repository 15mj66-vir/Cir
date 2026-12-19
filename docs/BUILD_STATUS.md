# Akhand Arth Param AI — Engineering Build Status

Last updated: 2026-12-20

## Operating rule

ChatGPT/GitHub first. Floot is deferred until a requirement demonstrably needs its app runtime, UI, database, deployment or connected resources. Continue in the existing Floot project and existing GitHub repository; do not create a parallel app. Do not claim external review, CI success, runtime connectivity or execution without evidence.

## Verified repository baseline

- Repository: `15mj66-vir/Cir`
- Existing Floot project: `85c43ee9-3f8c-49ea-aa6a-23dcf0d46161` (Grand Master AI Trading Super Hub).
- Audited mainline commit: `125092d616d89099cc13c6a9c88b035b65da6d7c`.
- Current feature work is spread across stacked PRs. Open PRs are not equivalent to merged mainline functionality.
- The 500-agent target is a governed catalogue, not 500 deployed or operational workers.

## Current feature work — GitHub evidence

| PR | Scope | Evidence-backed status |
|---|---|---|
| #20 | Dhan v2 read-only WebSocket adapter | Open; read-only adapter and synthetic/fake-socket tests; no live Dhan session or entitlement proven |
| #21 | SQLite durable department event outbox | Open; local SQLite durability/replay; not a distributed multi-host broker |
| #22 | Strict 500-agent governance port to mainline | Open; 500 disabled role manifests, least-privilege gates and tests; no worker deployment |
| #23 | Dhan stream durability readiness documentation | Open; documentation correction stacked on earlier work |
| #24 | Dhan packet/normalized snapshot identity validation | Open; read-only validation |
| #25 | Dhan stream sequence-gap and duplicate detection | Open; read-only stream integrity |
| #26 | Fail-closed market-data-to-risk readiness pipeline | Open; validates data quality, microstructure and known regime before advisory risk readiness |
| #27 | Reject future-dated and unordered bars | Open; rejects invalid completed-bar windows before downstream risk calculation |
| #28 | Validate strategy signals before paper proposals | Open; binds signal parameters to deterministic risk and paper-only proposal construction |
| #29 | Retry pending paper proposals after temporary data-gate failures | Open; preserves unexpired proposals after temporary data failure; still requires fresh eligible data and all paper gates |

These PRs are stacked/dependency-sensitive. Do not merge later work ahead of its dependencies. Do not describe any of the above as merged into main unless GitHub confirms the merge.

## Fresh review audit — 2026-12-20

A direct diff audit retrieved all ten PRs #20–#29 and recorded their changed paths:

- #20: Dhan WebSocket adapter, stream bridge, tests and adapter documentation.
- #21: SQLite event bus/outbox, stream publisher integration, tests and durability documentation.
- #22: agent manifest/registry governance and tests.
- #23–#25: Dhan stream durability wording, packet/snapshot identity checks, and sequence-gap/duplicate checks.
- #26–#27: market-data-to-risk readiness pipeline, completed-bar timestamp guards, tests and CI workflow change.
- #28–#29: signal validation, paper proposal workflow/API retry behavior and regression tests.

Formal GitHub review submissions: **0 of 10** for PRs #20–#29 at the time of this audit. This is a review-state observation, not a code-quality verdict.

CI evidence must be checked against each PR's exact latest head SHA. The PR descriptions report earlier successful runs for #20 and #21, but those descriptions alone do not establish the current head's CI result. For the remaining PRs, do not infer CI success from the presence of tests or a workflow file. PR #30's exact head previously returned no workflow runs and no combined statuses.

## Capability status by evidence level

| Capability | Status | Limitation / next proof |
|---|---|---|
| Typed trading, task and risk contracts | Implemented on mainline | Continue contract and integration tests |
| Deterministic planned-risk ceiling | Implemented on mainline | 0.5% per-trade planned risk including estimated costs; not a realized-loss guarantee |
| Market-event contracts and deterministic replay | Implemented on mainline | Synthetic/replay evidence is not a live exchange feed |
| Descriptive microstructure metrics | Implemented on mainline | Spread/depth/imbalance proxies; no claim of complete institutional order flow |
| Agent orchestration foundation | Implemented on mainline | Small initial cohort only; 500 catalogue entries remain disabled |
| Strict 500-role governance | Proposed in open PR #22 | Merge only after dependency, review and CI gates; no 500-agent runtime |
| Dhan REST/stream adapters | Partial, open PRs | No authenticated live Dhan session, subscription entitlement or production reconnect proof |
| Market-data quality → advisory risk pipeline | Partial, open PR #26 | Requires verified CI and lawful feed/sandbox integration |
| Signal validation → paper proposal | Partial, open PRs #27–29 | Paper-only; live order route absent |
| Paper order lifecycle | Implemented foundation on mainline | End-to-end broker sandbox and operational recovery evidence remain outstanding |
| External LLM provider gateway | Adapter/plumbing exists on mainline | Provider credentials, live API connectivity, per-provider acceptance and spend budgets not established |
| Fundamental analysis engine | Not implemented as a dedicated engine | Needs point-in-time financial data contracts and tests |
| Live NSE/BSE/MCX feed entitlement | Not connected/verified | Must prove entitlement and source capabilities by segment |
| Live option-chain ingestion | Not verified | Calculator foundation does not prove a live option-chain feed |
| Large strategy library / 10k–20k candidates | Research target only | Taxonomy and candidate generation are not validated strategies |
| Walk-forward strategy edge | Not established | Existing audit reported no proven edge on tested real Nifty/Bank Nifty bars |
| Intelligent capital allocation | Partial | Portfolio limits exist; full allocation engine not verified |
| 12-module probability center and cycle intelligence | Not verified as complete engines | Build and validate modules independently |
| Floot production integration | Not verified | Floot build-action quota currently blocks metered reads/writes; read-only project listing remains available |

## CI and validation policy

- Treat CI as unknown unless the exact latest head commit has a retrievable completed workflow result or status check.
- Do not reuse a previous branch's CI result after a new commit.
- A passing synthetic test suite does not establish live broker connectivity, exchange data entitlement or production readiness.
- Record exact workflow URL, head SHA, conclusion and test commands before marking a PR CI-passing.
- Do not merge stacked PRs until dependency order, code review, CI and integration evidence are complete.

## Next sequence

1. Retrieve exact head SHAs for PRs #20–#29 and audit CI workflow runs/status checks against each current head; record unknown where GitHub returns no evidence.
2. Review the stacked dependency chain and identify the earliest mergeable, independently validated PR; do not merge without explicit owner approval.
3. Add department task-envelope fields and contract tests: department/task/correlation IDs, schema version, source references, creation/expiry and status.
4. Extend risk readiness with instrument lot/tick, liquidity, portfolio exposure and execution-cost inputs; fail closed on missing data.
5. Add completed-bar setup/indicator contracts and tests preventing look-ahead/repainting.
6. Build benchmark setup implementations, then cost-aware backtest, walk-forward and out-of-sample validation.
7. Complete paper order/position/kill-switch lifecycle with failure injection, restart recovery and reconciliation.
8. Verify provider adapters independently using owner-configured server-side credentials and bounded spend budgets.
9. Resume Floot integration after its build-action quota resets; inspect existing project before any edits and wire authenticated health, paper state, risk and audit views.
10. Scale agent runtime only from the measured initial cohort after role tests, provider readiness, spend, latency and quality gates pass.

## Safety invariants

- INR 20,00,000 is simulated paper capital only.
- Planned per-trade risk ceiling: 0.5% including estimated costs. This is not a guarantee against gaps, slippage, outages, liquidity failure or rejected exits.
- 2% and 5% risk modes are prohibited.
- ATR-based trailing-stop framework remains the intended stop-management approach.
- Missing, stale, unordered, future-dated, synthetic, conflicting, unlicensed or identity-mismatched data must fail closed.
- Every paper proposal requires explicit human YES/NO approval; approval is hash-bound and does not bypass broker gates.
- No agent may self-approve, override deterministic risk or access broker credentials.
- No live order placement, broker credential changes, account changes, paid subscriptions, publishing or PR merge without separate explicit authorization.
