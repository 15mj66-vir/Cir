# 500-role agent catalogue (design registry)

Status: proposed role catalogue, not deployed agents. Generated as 50 domain families × 10 reusable specialist functions = 500 role definitions.

## Governance
- Every role is advisory. `live_order_permission=false` for all 500 entries.
- Agents consume immutable, timestamped data snapshots; stale or missing required data must produce `NO_TRADE` / `INSUFFICIENT_DATA`.
- Deterministic risk and permission services remain outside LLM authority.
- Each implementation needs a versioned prompt/tool contract, tests, model/provider budget, owner and audit retention policy.
- Activate only the subset needed for a task; do not launch all 500 for every market decision.
- This catalogue does not claim any agent is implemented, connected or running.

## Files
- `agent-registry.csv`: all 500 role definitions with stable IDs and default safety metadata.
