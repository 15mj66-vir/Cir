# Immutable Historical Artifact Store

## Behavior
- Stores raw bytes under a SHA-256 content-addressed path.
- Writes temporary files in the destination directory, flushes and fsyncs them,
  then publishes with an atomic no-replace hard link.
- Stores a canonical JSON manifest with schema version, digest, byte size and
  caller-supplied metadata.
- Repeated identical writes are idempotent; a different manifest for existing
  bytes is rejected rather than silently overwritten.
- Verification recomputes the artifact digest and checks canonical manifest
  bytes, schema, digest and size.
- Published files are marked read-only as defense in depth.

## Important limitations
- Local filesystem permissions are not a WORM guarantee. A privileged user can
  change permissions or replace files; production needs object-lock/WORM storage,
  versioning, access controls, audit logs and backup policy.
- A matching digest proves byte consistency, not provider authenticity,
  completeness, entitlement, licensing or correctness of parsed market records.
- This store does not download data, select sources, certify calendars or
  authorize portfolio analytics. It must be composed with the separate
  historical certification pipeline.
- No broker connectivity, credentials, signals, orders or live trading.
