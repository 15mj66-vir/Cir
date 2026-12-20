# Department Worker Authorization Policy

## Purpose

The DepartmentAuthorizer is a small policy boundary for internal worker identities. Each credential is scoped to one or more named departments and an explicit set of task actions.

## Permission vocabulary

- enqueue: submit a task into an authorized department.
- claim: lease queued work for the authenticated worker.
- read: inspect task status within the authorized department.
- acknowledge: mark a leased task successful.
- reject: fail or retry a leased task.

## Security properties

- Bearer tokens must contain at least 32 characters and are compared using constant-time comparison.
- Worker IDs and tokens must be unique.
- Every authorization decision checks both department membership and action permission.
- Invalid token, department, or permission returns one generic denial message to avoid leaking which check failed.
- Credentials are injected by the host application; this module does not store, print, or persist tokens.

## Deployment boundary

This is a policy primitive, not a complete identity provider. Authorization decisions should be recorded by the calling API with worker ID, department, action, outcome, and request correlation ID; never record the bearer token itself. Production API integration must load credentials from a secret manager, require TLS, rotate/revoke credentials, rate-limit failed authentication, audit successful and denied actions, and avoid placing bearer tokens in browser/mobile clients. Do not reuse the existing single-owner API token as a department-worker credential.
