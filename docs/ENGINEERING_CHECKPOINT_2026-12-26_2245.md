# Engineering checkpoint — 2026-12-26 22:45 IST

Repository: `15mj66-vir/Cir`
Run scope: GitHub-only, paper-only. No merge, deployment, live broker order, credential access, or risk-policy change.

## Exact-head CI recheck

| Workstream | Exact head | Push run | PR run | Result |
|---|---|---:|---:|---|
| Strategy Registry PR #113 | `fa0937c5b92356c4e5bd8eb8237657d4fb03e715` | 51959747349 | 51959749380 | Both completed successfully |
| Dhan historical PR #138 | `286bf297f614b0978fd7de517a3b4cc68a339d1f` | 51966569804 | 51966574031 | Both completed successfully |
| Ledger PR #139 | `45999c488ffed72987dfc730de43581bc32ba970` | 51974583874 | 51974589803 | Both completed successfully |

These are CI results for the listed commits only. They do not prove live Dhan entitlement/connectivity, exchange sequence continuity, strategy profitability, or production readiness.

## Current PR landscape observed

- PR #113: Strategy Registry; open/draft. Pagination and evidence cursor tests have exact-head CI evidence above. Branch dependency/divergence still requires review before integration.
- PR #114: Dhan read-only WebSocket bridge; open/draft. Local parser/outbox tests do not prove provider-issued sequence continuity. The provider's published descriptions conflict on feed granularity; do not call it exchange tick-by-tick.
- PR #118/#125: audit/lifecycle and kill-latch work is dependency-stacked and diverged. Do not wholesale transplant.
- PR #138: read-only Dhan historical adapter; epoch timestamp correction has exact-head CI evidence above. Credentials and paid entitlement were not used.
- PR #139: previous documentation checkpoint; exact-head CI is now successful.
- PR #140: sequence-isolation regression test stacked on PR #137. Search returned no exact-head workflow run in this check; do not claim it passed.

## Risk Guardian / PaperBroker acceptance still open

Issue #107 remains open. Required lifecycle scope includes durable one-time nonce consumption bound to Guardian identity and proposal digest; duplicate/concurrent/restart replay rejection; rollback/interrupted-write recovery; corrupt-ledger fail-closed restore; and atomic/recoverable coupling to order state plus audit intent.

Mainline source state must be inspected again before changing code. Existing PR #118/#125 are not safe to merge or transplant as complete branches because of their dependency/divergence. A fresh main-based, narrowly scoped outbox branch is the intended route.

## Next exact tasks

1. Fetch current main SHA and inspect the actual PaperBroker, Guardian nonce store, audit sink and lifecycle mutation implementations. Do not infer source state from older work logs.
2. Port only the minimal durable audit-outbox primitive to a fresh main-based branch, with one SQLite transaction for state + event intent where possible.
3. Add failure-injection tests for fill, partial fill, cancel, close, stop mutation, restart replay and JSONL delivery retry/dead-letter. Prove crash boundaries; do not claim cross-store atomicity unless the protocol demonstrates it.
4. Separately verify PR #140 exact head and its sequence-isolation regression.
5. Continue open-ended strategy discovery/evidence and leakage-aware walk-forward only after source/data provenance checks.

## Safety invariants

- ₹20,00,000 simulated paper capital.
- Planned per-trade risk ceiling 0.5%, inclusive of estimated costs; not a guarantee of realized maximum loss.
- Explicit human YES/NO for every trade.
- Independent Risk Guardian veto and kill switch remain mandatory.
- Paper-only; no live broker orders, production deployment, or PR merge without explicit owner approval.
- Never request or expose broker credentials/tokens.
