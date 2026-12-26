# Authorized Exchange Download Contract

## Purpose
Define a fail-closed boundary for future authorized NSE/BSE/MCX artifact
connectors. This module validates URL policy and observed response metadata;
it does not perform network requests.

## Transport requirements
A separately reviewed transport adapter must:
- use HTTPS with certificate and hostname verification;
- allow only exact, operator-configured hostnames;
- disable redirects and URL rewriting;
- apply a hard request timeout;
- stream and enforce the maximum byte limit before buffering the full response;
- validate the response content type;
- retain response status, ETag and Last-Modified metadata;
- never log credentials, cookies, authorization headers or private keys.

The transport must not treat this contract as proof that these controls were
actually enforced. The validator records the transport's TLS-verification
assertion; independent integration tests are required for the concrete client.

## Current implementation
- Exact host allowlist; no wildcard or suffix matching.
- HTTPS only, no URL credentials, fragments or non-standard ports.
- Redirects forbidden.
- HTTP status must be 200 (partial-content responses are rejected).
- Body must be bytes and fit configured byte limit.
- Content-Type must match an explicit allowlist.
- Content-Length, when present, must parse, fit the byte limit and match bytes
  received.
- SHA-256, byte size, ETag and Last-Modified are returned as artifact metadata.

## Important limitations
- No HTTP client, DNS resolver, retry logic, streaming implementation or
  credential handling is included.
- A caller-provided `tls_verified=True` is an assertion, not cryptographic
  proof. The real transport must independently verify certificates/hostnames.
- URL hostname allowlisting alone does not prevent DNS rebinding or unsafe
  address resolution. A production transport needs controlled DNS/IP policy,
  network egress restrictions and protection against private/link-local targets.
- No exchange-specific endpoint is enabled by this module. A host must be
  configured only after official source review and a matching active data
  entitlement has been independently verified.
- This does not establish data licensing, source authenticity, completeness,
  correctness or permission to redistribute.

Research-only. No broker connectivity, credentials, trading signals, orders
or live execution.
