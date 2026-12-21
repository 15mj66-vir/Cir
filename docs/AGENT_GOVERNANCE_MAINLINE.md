# 500-agent governance on the mainline

## Current catalogue state

The main branch contains 500 role definitions across 20 departments (25 roles each). All 500 entries are disabled and none of the entries is a deployed worker. The catalogue remains a planning/role inventory, not a running 500-agent fleet.

## Versioned manifest

`src/akhand_arth/agent_manifest.py` migrates each legacy catalogue entry into a strict v1 manifest. The manifest captures:

- Stable agent ID, role, department and accountable-owner placeholder.
- Input/output contract IDs and dependencies.
- Per-role spend and latency budgets.
- Role-specific test identifiers and prompt version.
- Evidence maturity: definition-only, synthetic-tested, integration-tested or operational.
- On-demand activation intent, catalogue approval and runtime-enabled states.
- Explicit permissions, evidence requirement and independent-review requirement.

Migration deliberately sets catalogue approval and runtime enablement to false, evidence to `definition_only`, spend to zero, and test/prompt fields to visibly unassigned placeholders. This is not a claim that all roles are ready.

## Least privilege

- `risk_override`, `broker_api_connect`, `broker_order` and `live_execution` must be explicitly false for agent workers.
- `paper_order` is scoped to the dedicated AAP-321 paper simulator role only.
- Broker credentials stay in the isolated broker adapter, never in agent workers.

## Runtime gate

A role is eligible only if catalogue approval and runtime enablement are explicitly true, a worker is deployed, its provider is ready, role-specific tests pass, evidence is integration-tested or operational, the prompt version is assigned, and any external provider has a positive spend budget. Missing evidence fails closed.

This gate does not enable any of the current 500 catalogue entries. All remain disabled until each role independently satisfies the deployment checklist.

## Validation

The registry loader now validates both the existing disabled catalogue invariants and the strict v1 governance migration. Offline tests cover all 500 roles, department balance, duplicate IDs, forbidden permissions, paper-order scope, missing governance fields, and runtime eligibility.
