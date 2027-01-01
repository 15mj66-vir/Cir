# Akhand Arth Param AI — Integration Execution Plan

**Canonical engineering repository:** `15mj66-vir/Cir`  
**Current integration branch:** `feat/universal-model-gateway`  
**Operating mode:** research + paper only; no live broker order route  
**Deployment target requested by owner:** Emergent (deployment is pending authenticated access)  
**Existing app boundary:** preserve the existing Super Hub; do not create a parallel product.

## 1. Verified baseline

| System | Evidence available | Current status | Next action |
|---|---|---|---|
| GitHub | Repository `15mj66-vir/Cir`; provider gateway branch is 5 commits ahead of `main` at initial review | Connected; engineering source | Continue implementation and CI on the existing branch |
| AI provider gateway | `model_gateway.py`, provider template, advisory runner and offline tests | Implemented in code; not provider-connected | Configure server-side keys/model IDs only in the hosting secret manager, then smoke-test each provider |
| API integration | FastAPI paper API and authenticated model-provider readiness endpoint | Code added; deployment not verified | Run CI, deploy service and verify authenticated readiness endpoint |
| Notion | Found `Master Continuous Log` and `Grand Master Technical Documentation v1.0` | Connected; documentation found, page verification state is unverified | Preserve as design/history source; reconcile claims against GitHub code and test evidence |
| Emergent | User reports 110 available credits; no authenticated browser session saved yet | Access pending; no deployment performed | Owner must sign in through the secure browser profile handoff and save the profile |
| Dropbox | Connector tools are available | Project backup not yet audited or created | Inventory the project backup folder before any upload; do not overwrite existing files |
| Floot | Existing project is identified in the canonical scope document | Existing app; no new deployment performed in this phase | Preserve as existing app boundary; only use Floot for Floot-specific operations |
| Replit | Connector available, but engineering is being performed in GitHub | Not selected for this build | Do not duplicate the engineering repository |
| Dhan / market data | Existing docs describe a read-only Dhan snapshot adapter; real entitlement is not established by code | Adapter status must be revalidated; no live order route | Test only with authorized server-side credentials and verified data entitlement |

A connector being listed does not prove that the external account is authenticated, that an API entitlement exists, or that an end-to-end workflow succeeds.

## 2. Integration order

### P0 — Preserve and baseline
- Keep `15mj66-vir/Cir` as the engineering source.
- Work on a feature branch and submit reviewable commits.
- Keep Notion as historical requirements/design context, not as proof of implementation.
- Do not delete, replace or overwrite existing project assets.
- Capture exact commit, branch, tests, deployment URL and verification evidence for every integration.

**Exit gate:** reproducible GitHub baseline and a working CI workflow.

### P1 — Universal AI provider gateway
- One server-side gateway for OpenAI, Anthropic/Claude, Gemini, xAI/Grok, Perplexity, DeepSeek, OpenRouter, Groq, Mistral, Together and optional Ollama.
- Use per-provider model identifiers and server-side secrets.
- Expose only configured provider/model identifiers to the authenticated app readiness endpoint.
- Keep agent output advisory; deterministic risk and user approval remain authoritative.
- Record provider, model, latency, usage/cost and failure state without logging credentials or sensitive prompts.

**Exit gate:** CI passes; each provider has a separate authenticated smoke-test record before it is marked connected.

### P2 — App/service API bridge
- Deploy the FastAPI service in a reachable server environment.
- Configure API token and Risk Guardian keys in managed server-side secrets.
- Configure persistent data directory and backup/restore.
- Bind app dashboard to health, provider readiness, paper state, options and risk endpoints.
- Require authentication for every non-health endpoint.
- Test restart, duplicate requests, kill switch, stale-data rejection and audit integrity.

**Exit gate:** authenticated app-to-service smoke test and paper-only end-to-end evidence.

### P3 — Emergent deployment
- Use the existing Emergent project if it is the Akhand Arth project; do not create a second app unless the existing project cannot be reused.
- Connect the GitHub repository/branch through Emergent's supported GitHub integration.
- Inspect the generated deployment plan before consuming credits.
- Deploy a non-live staging build first.
- Configure environment secrets in Emergent's server-side secret/settings UI; never paste credentials into source code or chat.
- Run health, provider-readiness and paper-state checks.
- Record actual Emergent credit usage and remaining balance only as shown by Emergent.

**Blocked on:** authenticated Emergent browser profile. User-reported 110 credits are not yet independently verified.

### P4 — Documentation and backup integrations
- Keep Notion's Master Continuous Log and technical documentation linked to GitHub commits, PRs and release evidence.
- Update the existing Notion pages rather than creating competing master documents.
- Before Dropbox backup, inventory existing Akhand Arth folders and avoid overwriting or duplicating backups.
- Store release bundles, architecture exports and test evidence with version/commit identifiers.

**Exit gate:** Notion update verified by read-back; Dropbox backup verified by listing the uploaded artifact.

### P5 — Market data and broker adapters
- Validate Dhan read-only snapshots and WebSocket separately.
- Verify account access, scopes, market-data entitlements, symbol/contract mapping, freshness and source provenance.
- Add NSE/BSE/MCX sources only with lawful entitlements and documented terms.
- Keep broker order submission disabled. Paper adapter only until the separate compliance, risk and authorization gates pass.

**Exit gate:** repeatable data-quality and reconnect/replay tests using an entitled source.

### P6 — Specialist agents and decision services
- Start with a small, measured specialist cohort.
- Add provider-backed model runners behind the existing typed `AgentTask`/`AgentFinding` contracts.
- Require independent deterministic Risk Guardian review and cross-review.
- Scale the 500 logical specialist roles only after measured quality, latency, reliability and spend gates pass.

**Exit gate:** reproducible evaluation results; agent outputs cannot place orders or bypass controls.

## 3. Secret configuration inventory

The following are names of secrets/configuration variables, not values. Populate them only in the deployment platform's server-side secret manager:

- `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GEMINI_API_KEY`, `XAI_API_KEY`
- `PERPLEXITY_API_KEY`, `DEEPSEEK_API_KEY`, `OPENROUTER_API_KEY`
- `GROQ_API_KEY`, `MISTRAL_API_KEY`, `TOGETHERAI_API_KEY`
- `AKHAND_MODEL_OPENAI`, `AKHAND_MODEL_ANTHROPIC`, `AKHAND_MODEL_GEMINI`, `AKHAND_MODEL_XAI`, `AKHAND_MODEL_PERPLEXITY`
- Remaining model IDs: `AKHAND_MODEL_DEEPSEEK`, `AKHAND_MODEL_OPENROUTER`, `AKHAND_MODEL_GROQ`, `AKHAND_MODEL_MISTRAL`, `AKHAND_MODEL_TOGETHER`, `AKHAND_MODEL_OLLAMA`
- API service: `AKHAND_API_TOKEN`, `AKHAND_GUARDIAN_KEYS_JSON`, `AKHAND_DATA_DIR`
- Optional provider endpoints: `AKHAND_BASE_URL_<PROVIDER>`

Do not place credentials in GitHub files, Notion, Dropbox, browser-visible frontend variables, logs or chat.

## 4. Definition of complete integration

A component may be marked:

- **CODED:** implementation exists in GitHub.
- **CI-PASSED:** automated checks passed on the exact commit.
- **DEPLOYED:** a deployment platform reports a successful deployment.
- **CONNECTED:** authenticated end-to-end call succeeded.
- **VERIFIED:** repeatable tests, failure handling and audit evidence exist.
- **PRODUCTION-READY:** security, compliance, monitoring, rollback, runbooks and owner authorization are complete.

Never mark a provider or app as connected solely because an adapter or connector is available.

## 5. Permanent safety constraints

- Paper/research mode by default; no live orders.
- Configured paper capital: INR 20,00,000.
- Planned per-trade risk ceiling: 0.5% inclusive of estimated costs; not a guarantee against gaps or execution loss.
- Every future live entry requires explicit user YES/NO approval for the exact proposal.
- Kill switch, idempotency, reconciliation, stale/unlicensed-data rejection and audit are mandatory.
- No guaranteed profit or zero-loss claims.
