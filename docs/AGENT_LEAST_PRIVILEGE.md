# Agent manifest least-privilege policy

## Catalogue and runtime are separate

All 500 specialist roles may exist in the catalogue and be eligible for on-demand scheduling only after their runtime evidence gates pass. A catalogue entry does not mean a worker is deployed, a model is connected, or a trade is authorized.

## Credential boundary

- Every agent worker has \`broker_api_connect=false\`.
- Broker credentials and broker API sessions belong to one isolated server-side adapter service.
- Market-data and account-read access are mediated by that service and scoped by the task.
- No agent prompt, tool manifest, or worker process receives the broker token.

## Paper execution boundary

- Exactly one role, \`AAP-321 Paper Execution Simulator\`, may have \`paper_order=true\`.
- All other 499 roles have \`paper_order=false\`.
- Specialist agents can analyze and propose; only the dedicated simulator can submit to the internal PaperBroker.
- The simulator remains paper-only. This permission does not grant Dhan order placement, modification, cancellation, or live execution.

## Privileged permissions

Every role must explicitly keep \`risk_override=false\` and \`live_execution=false\`. The deterministic risk engine, per-trade 0.5% planned-loss ceiling, kill switch and explicit human Yes/No approval remain outside the agent permission model.

## Acceptance checks

- Catalogue has exactly 500 unique role IDs.
- All 500 are on-demand definitions; none is treated as a deployed worker solely because \`enabled=true\`.
- No role has broker API credentials or direct broker-order permission.
- Only AAP-321 has internal paper-order permission.
- Risk override and live execution remain false for every role.
- A definition-only role is not dispatched until runtime, provider, role tests and evidence are verified.
