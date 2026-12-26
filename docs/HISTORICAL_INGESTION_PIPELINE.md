# Historical Ingestion and Certification Pipeline

## Pipeline
1. Validate source configuration and explicit DownloadPolicy.
2. Download with HTTPX streaming, HTTPS host allowlist, redirects disabled,
   environment proxy inheritance disabled, identity encoding, timeout and byte cap.
3. Count records and parse the canonical OHLCV CSV schema.
4. Store original bytes under SHA-256 content-addressed paths with a provenance
   manifest; verify stored bytes and manifest before continuing.
5. Bind parsed records to the downloaded artifact digest and parser version.
6. Verify operator-pinned Ed25519 exchange-calendar signatures.
7. Run signed-calendar, session, OHLCV quality, provenance and multi-source
   reconciliation certification gates.

## Required operator inputs
- Exact HTTPS host allowlist and active data-use entitlement represented by a
  caller-supplied DownloadPolicy; this module does not issue or infer licenses.
- Per-source provider, instrument, timeframe, session, schema and retrieval time.
- Versioned exchange calendar, detached signature, key ID and expected publisher.
- Independently verified and operator-pinned Ed25519 public-key registry.
- Artifact storage root and retention/access policy.

## Fail-closed behavior
Any missing source field, failed download, invalid CSV, storage mismatch,
untrusted calendar signature or certification failure blocks the combined result.
No canonical source is chosen, no records are modified, and no trading
authorization is produced.

## Production limitations
- The optional injected HTTP transport mapping is a deterministic test seam;
  production callers should omit it.
- HTTPX TLS verification is enabled, but this module does not pin DNS resolution
  to the socket connection or enforce public-IP egress restrictions. Production
  still requires a controlled egress proxy/firewall or a transport that prevents
  DNS rebinding and loopback/private/link-local/reserved IP access.
- Local filesystem immutability is not WORM storage. Production requires
  object-lock/versioning, IAM, audit logs, backups and retention governance.
- A valid Ed25519 signature proves control of the private key corresponding to
  an operator-pinned public key; it does not prove key-registry trust, data
  completeness, licensing or accuracy.
- No official exchange endpoint, key or entitlement is embedded or presumed.
- No broker credentials, orders, live execution or trade signals are enabled.
