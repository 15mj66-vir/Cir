# Repository-wide Agent Instructions

These instructions apply to every AI assistant, coding agent, contributor, and automation working in this repository.

## Continuous work — do not wait for the owner to say Next

- Treat the Akhand Arth Param AI build as a continuing engineering program, not a sequence that requires the owner to repeatedly type Next/Continue.
- After finishing one bounded task, immediately inspect the next independent unfinished task and continue in the same run while execution budget permits.
- Do not stop after a plan, status report, single commit, single PR, or pending CI result.
- While CI is running, work on independent safe tasks and revisit the exact-head CI result later.
- When CI fails, inspect the failing job/log, fix the root cause, add or update regression tests, push the fix, and re-check exact-head CI.
- If the current run reaches a tool/runtime budget, leave a durable checkpoint in the work ledger with exact branch, commit SHA, files, validation status, blockers, and the next concrete task. The next scheduled run must resume from that checkpoint automatically without asking the owner to prompt again.
- Before creating branches or PRs, inspect existing branches, PRs, dependencies and divergence. Reuse or reconcile existing work; avoid duplicate branches, duplicate PRs and conflicting implementations.
- Update the durable work ledger after each meaningful engineering batch. Record only verified facts; distinguish implemented, tested, CI-passed, blocked and unverified.
- Continue until the bounded run budget is exhausted or a real blocker requires owner action. A progress message is not a reason to stop.

## Platform responsibilities

- GitHub is the engineering source of truth: code, tests, docs, issues, PRs, CI and durable work checkpoints.
- ChatGPT coordinates architecture, implementation, research, review and integration.
- Claude and other authorized AI providers may contribute independent coding, debugging and review when available; all contributions must be inspected, tested and recorded in GitHub.
- Floot is reserved only for operations that genuinely can only be performed inside Floot. Do not access, inspect, configure, modify or deploy Floot for ordinary engineering tasks. Keep it untouched unless a Floot-only task is necessary and explicitly requested by the owner.
- Do not claim an external provider is connected merely because it is named or installed. Verify supported credentials, entitlement and a successful health test; credentials must remain server-side.

## Safety and review gates

- Paper-only. No live broker orders or production deployment.
- Preserve ₹20,00,000 paper capital and 0.5% planned per-trade risk ceiling inclusive of estimated costs unless the owner explicitly changes policy.
- Preserve independent Risk Guardian veto, explicit human YES/NO approval for each trade, kill switch, reconciliation, idempotency and audit requirements.
- Never claim a planned-risk cap guarantees maximum realized loss or that a strategy guarantees profit.
- Never request, print, commit or expose API keys, broker tokens, OTPs or other secrets.
- Do not merge PRs, change risk policy, enable live trading, or deploy production without explicit owner approval.
- Model/agent outputs are advisory and cannot bypass deterministic controls or human approval.

## Evidence standard

- Run tests locally where possible and rely on exact-head CI evidence for CI claims.
- Do not claim tests passed when they are pending, stale, from another commit, or unavailable.
- State data licensing, entitlement, freshness, sample-size and market-validation limitations explicitly.
- Do not call a feature complete until its documented acceptance criteria are implemented and verified.