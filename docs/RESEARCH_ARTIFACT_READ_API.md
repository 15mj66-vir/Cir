# Department-Scoped Research Artifact Read API

The artifact store now supports department-filtered reads and correlation queries. A separate opt-in FastAPI router exposes read-only endpoints:

- `GET /v1/departments/{department_id}/artifacts/{artifact_id}`
- `GET /v1/departments/{department_id}/correlations/{correlation_id}/artifacts`

Every request requires a bearer token authenticated by `DepartmentAuthorizer` with the `READ` permission for the requested department. The store applies the department filter in the SQL query; a caller cannot fetch another department's artifact by guessing its artifact ID. Cross-department artifact IDs return 404 to avoid disclosing their existence, while a caller lacking permission for a department receives 403.

The router is separate and opt-in. The host must explicitly include it with a configured artifact store and authorizer. It is read-only and does not start workers, access market feeds, or invoke trading execution.

The artifact response includes correlation ID, department ID, source references, timestamp, schema version and the stored finding payload. The store verifies the canonical SHA-256 fingerprint on every read.
