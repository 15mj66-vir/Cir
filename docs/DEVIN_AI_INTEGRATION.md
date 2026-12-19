# Devin AI Integration — Akhand Arth Param AI

## Decision
Devin is an optional external Autonomous Software Engineering provider for the existing Grand Master AI Trading Super Hub. It is not one of the market-analysis agents and must not be treated as a trading decision maker.

## Intended responsibilities
- Inspect the authorized GitHub repository and explain its architecture.
- Take explicitly assigned engineering tickets.
- Implement changes on feature branches.
- Run tests and report actual test evidence.
- Open pull requests for human review.
- Assist with debugging and code review remediation.

## Free-first constraint
Devin's official pricing page currently lists a Free plan with a light quota for coding with agents, limited model availability, unlimited inline edits, and unlimited Tab completions. Pro is listed at $20/month and includes cloud agents. Teams is listed at $80/month. Do not assume cloud sessions or API automation are available on the Free plan. Confirm entitlements in the account before enabling any API workflow. See https://devin.ai/pricing.

Therefore:
- Keep Devin optional and disabled until the user connects it.
- Use the Free plan only for work actually available in that plan.
- Do not purchase credits, upgrade, enable auto-reload, or incur paid usage without explicit approval.
- If cloud agent/API features require a paid tier, keep the integration in manual/deferred mode under the user's free-first budget.

## GitHub connection procedure
1. User opens https://app.devin.ai/ and signs in.
2. In Devin Settings → Integrations → GitHub, connect GitHub.
3. Grant access only to repository 15mj66-vir/Cir, not all repositories, if selective access is offered.
4. Keep the default branch protected; ask Devin to work on feature branches only.
5. Require CI checks and human review before merge.
6. Start with read-only repository analysis; grant write access only when needed for a scoped engineering task.
7. Verify the integration by asking Devin to inspect README.md and report the current branch and repository structure.

## API integration (deferred)
Official Devin API documentation: https://docs.devin.ai/api-reference/overview
- Current API structure uses Organization API v3 under https://api.devin.ai/v3/organizations/*.
- Documentation recommends service-user credentials with role-based access controls; service-user keys use the cog_ prefix.
- Store keys only in managed server-side secrets. Never put them in Git, Floot source, prompts, screenshots, or chat.
- Do not enable API automation until the user's plan entitlement, API availability, rate limits, and cost model are verified.
- Any future session creation must be initiated by an approved engineering task, with repository allowlisting, bounded scope, and PR-only delivery.

## Security boundaries
Devin receives no Dhan credentials, exchange credentials, market-data secrets, broker permissions, or live trading permissions. It cannot change deterministic risk limits, approval requirements, kill-switch policy, or production trading configuration. It cannot merge its own PRs or deploy to production.

## Verification checklist
- [ ] User has signed in to Devin.
- [ ] Free-plan capabilities checked; no paid usage enabled.
- [ ] GitHub connection is active.
- [ ] Only the intended repository is authorized.
- [ ] Branch protection and required checks are enabled.
- [ ] Devin can read repository and report structure.
- [ ] A test change is delivered as a feature branch/PR.
- [ ] Human review confirms the diff and tests.
- [ ] No secrets or broker credentials are exposed.

## Current status
Documented and prepared in the 500-agent foundation branch. Devin is not yet connected to the user's account or repository. Floot integration remains pending until the Floot daily build-action quota resets.
