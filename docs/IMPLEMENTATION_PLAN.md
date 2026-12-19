## 5. Current verified repository facts
- The repository default branch is `main`; this workstream is being developed on `feat/500-agent-foundation`.
- The feature branch now contains a 500-role registry, typed task/result contracts, bounded dispatch planning, workflow planning, a framework-neutral safety-gated runner, and a credential-free model-provider gateway interface.
- The canonical runtime registry is `config/agent_registry.json`; the supplemental CSV is taxonomy documentation, not a second runtime source of truth.

## 6. ChatGPT-owned workstream checkpoint — 20 Dec 2026
Completed on branch `feat/500-agent-foundation`:
- Added a 500-role supplemental domain/function CSV taxonomy. The canonical runtime registry remains `config/agent_registry.json` (500 entries across 20 departments).
- Added bounded `build_dispatch_plan` to `src/agent_runtime/registry.py`. It rejects unknown IDs, duplicates, over-budget cohorts and any enabled or privileged agent; it does not activate agents or call model providers.
- Added versioned JSON Schemas for agent task and result envelopes under `schemas/`.
- Added typed Python task/result contracts and fail-closed validation for UUIDs, snapshot presence, role budgets, confidence, role versions, hashes and timestamps.
- Added an example fail-closed runtime policy with the runtime disabled by default.
- Added workflow planning and a framework-neutral runner with evidence, independent-review, deterministic-risk, human-approval, paper-execution and audit-finalization gates.
- Added GitHub Actions CI for compilation, JSON/schema validation and unit tests.

Verification boundary:
- GitHub Actions run 50529947928 completed successfully for the workflow runner checkpoint.
- The 500 role definitions remain disabled and not deployed. Dispatch planning does not activate or execute agents.
- Floot application UI, Dhan, live market data, broker integrations, real approval UI and production deployment remain separate pending workstreams.

## 7. Governed workflow runner checkpoint — 20 Dec 2026
- Added `src/agent_runtime/workflow.py`: bounded workflow plan contract with fixed node order and no broker/live authority.
- Added `src/agent_runtime/runner.py`: injected, framework-neutral runner. It fails closed on evidence, review, risk, approval, execution or audit failures.
- Added `tests/test_agent_workflow.py` and `tests/test_agent_runner.py` for ordering, approval rejection, risk/review fail-closed behavior, execution failure and research-only no-execution behavior.
- GitHub Actions run 50529947928 completed successfully: compile, JSON validation and unit tests all passed.
- This is tested workflow orchestration logic, not an operational LangGraph deployment.

## 8. Model-provider gateway checkpoint — 20 Dec 2026
- Added `src/agent_runtime/providers.py` with typed model request/response envelopes, an injected provider protocol and a deterministic provider router.
- Provider identifiers are restricted to OpenAI, Anthropic and Ollama; the module does not contain credentials or vendor SDK calls.
- Fallback is opt-in and only proceeds after explicitly transient provider failures. Authentication/policy-style failures do not trigger fallback.
- Responses are checked for provider identity, request ID, model, schema version and non-empty content.
- Added `tests/test_agent_providers.py` covering successful routing, transient fallback, non-transient failure, empty output, request mismatch, duplicate routes and unavailable providers.
- The new provider gateway and its tests have been committed to the feature branch. A CI run for the latest provider commits has not yet been confirmed; do not treat this gateway as vendor-connected or production-tested.
