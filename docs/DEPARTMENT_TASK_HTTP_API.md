# Department Task HTTP API Integration

The engine API can optionally expose department task routes when the host injects a DepartmentAuthorizer. If no authorizer is supplied, department routes are not registered. A SQLiteTaskQueue is created under the configured data directory unless the host injects an existing queue.

Routes:

- POST /v1/departments/{department_id}/tasks — enqueue a versioned task; the envelope department must match the authenticated worker scope.
- POST /v1/departments/{department_id}/claim — claim only tasks in the authenticated worker's department.
- GET /v1/departments/{department_id}/tasks/{task_id} — read only within the authenticated department.
- POST /v1/departments/{department_id}/acknowledge — acknowledge a valid lease owned by the authenticated worker.
- POST /v1/departments/{department_id}/reject — reject/retry a valid lease owned by the authenticated worker.

Each endpoint checks the bearer token against the requested action and department. The department scope comes from the credential, not from trusting the route parameter alone. Lease tokens are returned only to the claiming worker and are required for fenced completion/rejection.

The host must inject worker credentials from a secret manager and use TLS. Do not put worker tokens in browser/mobile code or reuse the existing owner API token. The router only moves tasks; it does not start workers, call LLM providers, create proposals, or place paper/live orders. Worker runtime, Risk Guardian decisioning and human approval remain separate gates.
