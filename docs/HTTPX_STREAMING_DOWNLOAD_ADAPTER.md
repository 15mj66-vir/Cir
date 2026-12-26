# HTTPX Streaming Exchange Download Adapter

## Scope
This adapter implements one bounded HTTPS GET for a URL already authorized by
an operator's source and entitlement workflow. It does not discover endpoints,
scrape websites, authenticate exchange accounts, or infer licensing.

## Enforced by the default client
- Exact hostname allowlist checked before the request.
- HTTPX client uses certificate verification (`verify=True`).
- Environment proxy variables are ignored (`trust_env=False`).
- Redirect following is disabled; only HTTP 200 is accepted.
- Request timeout is bounded by the policy.
- Requests ask for identity encoding; compressed responses are rejected.
- Content-Length is checked before streaming when present.
- Response chunks are accumulated only while the configured byte cap holds.
- Response content type, final URL, body size and digest are validated.
- ETag and Last-Modified are retained as artifact metadata.

## Test seam
The private `_transport` argument exists only for deterministic tests.
Injecting it bypasses the normal network/TLS stack. The returned metadata
explicitly marks that a test transport was injected and does not claim that TLS
was verified. Production callers must omit this argument.

## Deployment requirements not solved here
- DNS resolution and IP pinning are not implemented. Exact host allowlisting
  does not by itself prevent DNS rebinding or a compromised DNS answer.
- Production egress must block loopback, private, link-local, multicast,
  reserved and metadata-service IP ranges, and should pin validated DNS answers
  to the actual connection to prevent rebinding.
- Network-level egress allowlists, certificate/hostname verification tests,
  and operational monitoring are required.
- This adapter does not persist files. A separate atomic, immutable artifact
  store with access controls and retention policy is the next layer.
- No exchange-specific host is authorized by this code. Host entries must be
  populated only after official source verification and an active matching
  data entitlement.

Research-only. No broker access, credentials, orders, signals or live trading.
