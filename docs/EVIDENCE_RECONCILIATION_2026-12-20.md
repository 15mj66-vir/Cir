# Evidence reconciliation — 20 December 2026

## Purpose

This checkpoint reconciles the current default-branch build ledger with the repository's merged Phase 1–3 audit and the currently open, stacked engineering PRs. It does not activate services or change trading permissions.

## Verified repository evidence

- Repository: `15mj66-vir/Cir`.
- The Phase 1–3 consolidation PR #8 is reported by GitHub as **closed and merged** on 2026-12-19 20:29 UTC. Its merged content includes the audited engine, paper-only controls, strategy/backtest components and provider gateway fixes.
- The main-branch `docs/AUDIT_2026-12-19.md` records 189 Python tests passing on Python 3.13, separate CrewAI tests passing, Ruff clean and 94% coverage for the audited consolidation. Treat this as the audit's recorded evidence; do not generalize it to later open PR heads.
- The same audit explicitly reports no proven strategy edge. In particular, Nifty 15-minute Liquidity Sweep is negative (1,843 trades, mean -0.15R, t=-6.4). The tested strategies must not be promoted to paper signals without further independent validation.
- Main-branch Python CI run #783 (run ID 50552461716) completed successfully. This is mainline evidence, not evidence for every open PR.

## Open work and dependency boundaries

- PR #20: read-only Dhan v2 WebSocket adapter. Synthetic packet/fake-socket tests do not prove account connectivity or entitlement.
- PR #21: SQLite event outbox, stacked on #20; single-database design, not a distributed broker.
- PRs #32–#37: department task queue/API/worker/lease/registry/identity chain. These are stacked dependencies; review and validate in order. PR #37 states that only `core-research` has an operational orchestrator; the other departments are intake/catalogue only.
- PR #38: documentation refresh. Its exact head CI must be checked separately before marking it validated.
- PRs #5 and #6 remain open historical Phase 2/3 branches, but PR #8 has consolidated their audited work into the merged Phase 1–3 baseline. Do not mistake their open state for absence of the consolidated implementation, and do not merge stacked duplicates without diff review.

## Evidence status

| Capability | Status | Boundary |
|---|---|---|
| Phase 1–3 consolidated engine | Merged baseline; audit tests recorded | Main CI success does not validate later PR heads |
| 500 specialist-role catalogue | Defined, not deployed | Not 500 running agents or distinct models |
| Executable advisory cohort | 3 deterministic agents recorded | Provider credentials and live model calls unverified |
| Paper proposal / human YES-NO | Implemented in audited baseline | Paper-only; no live broker route |
| Risk planned-loss ceiling | 0.5% including estimated costs | Not a realized-loss guarantee |
| Strategy/backtest | Implemented and tested | Existing real-data audit found no proven edge |
| Dhan WebSocket | Open PR work | No real account connection or entitlement verification |
| Durable department queue | Open stacked PR work | Single SQLite database; not multi-host distributed |
| 20-department operations | Catalogue/intake work in PR chain | Only core-research orchestrator currently registered |
| Floot end-to-end integration | Outstanding | Requires actual Floot runtime, secrets and deployment access |
| OOS/walk-forward strategy validation | Outstanding as release gate | No strategy has demonstrated robust positive edge |

## Next bounded engineering sequence

1. Obtain exact-head CI for the current PR #38 and the dependency chain before relying on it.
2. Review PR #32 → #33 → #34 → #35 → #36 → #37 in dependency order; verify exact head SHAs, tests and permission boundaries.
3. Add failure-injection tests for task lease expiry, duplicate dispatch, worker restart and malformed persisted state.
4. Integrate only one department vertical slice through queue, authenticated dispatch, advisory result, Risk Guardian veto and append-only audit.
5. Keep all market signals disabled for paper proposals until data entitlement/freshness, strategy evidence, sizing, costs and human approval gates pass.

## Safety invariants

- ₹20,00,000 simulated paper capital only.
- Maximum planned risk 0.5% per trade including estimated costs; gaps, slippage, outages and failed exits can exceed it.
- Missing, stale or unauthorized data fails closed.
- Every paper proposal requires explicit human YES/NO.
- Risk Guardian veto, kill switch, margin/liquidity checks and audit trail remain mandatory.
- No live trading, broker order placement, credentials, billing changes, paid services, publishing or PR merge is authorized by this checkpoint.
