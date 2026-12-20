# Department-Scoped Durable Queue Operations

SQLiteTaskQueue stores the owning department on every task row. Claims can be restricted to a department, and status reads can be constrained to the same scope. A worker integration must always pass the authenticated principal's department ID to these methods; do not expose unscoped claim/read operations to department workers.

Existing databases created before the department_id column was added are migrated in place. The migration adds the column and backfills it from each stored versioned task envelope before creating the department/status claim index.

This is defense in depth, not a substitute for authentication: callers must first authenticate a worker and authorize its department/action using DepartmentAuthorizer. The API must not accept a department identity from an untrusted request body when a credential-bound principal is available.
