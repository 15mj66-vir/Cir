# Versioned Exchange Calendar Adapter

## Scope
`validate_versioned_exchange_calendar` validates a caller-supplied calendar
manifest and normalizes its sessions into the shape consumed by
`validate_exchange_sessions`. It checks IANA timezone, version and publication
metadata, effective date range, holidays, unique session IDs/dates, timezone-aware
open/close timestamps, special-session labels, and non-overlapping breaks.

## Required manifest fields
`calendar_id`, `schema_version`, `provider`, `publication_id`, `exchange`,
`segment`, `timezone`, `retrieved_at`, `effective_from`, `effective_to`,
`sessions`, and `holidays`.

Each session supplies `session_id`, `session_date`, `open`, `close`, and
optional `breaks` containing timezone-aware `start` and `end` timestamps.
Optional `session_type` is preserved (default `regular`) for special sessions.

## Critical trust boundary
This is a validator and normalizer, not an exchange feed connector. A SHA-256
digest makes the normalized manifest content reproducible; it does not prove
that the provider or publication is genuine, that the calendar is complete, or
that it is legally licensed. The output explicitly sets
`authority_authenticated=false`. No NSE/BSE/MCX hours, holidays, or special
sessions are embedded or inferred. A trusted, versioned official calendar
source and independent authenticity controls remain required.

Research-only. No broker access, orders, signals, or live execution.


## Certification integration
`certify_historical_artifacts_with_calendars` accepts the same artifact inputs
as `certify_historical_artifacts`, plus a `calendar` manifest for each source.
It validates and normalizes each manifest, then passes those normalized session
windows and only parser-derived bars into the certification gates. The returned
certification ID is bound to each calendar content digest and version metadata.
An invalid calendar blocks certification before the other gates run.

The integration still sets `authority_authenticated=false`: supplying a
provider name, publication ID, and deterministic digest does not authenticate
the publisher. Official source retrieval, signature/key verification, licensing
checks, and exchange-specific calendar coverage remain separate work.


## Ed25519 publisher signature verification
The next layer adds `verify_calendar_ed25519_signature` and
`certify_historical_artifacts_with_signed_calendars`. The detached signature
covers deterministic UTF-8 JSON (sorted keys, compact separators) of the full
calendar manifest, excluding only detached `signature`, `signature_b64`, and
`key_id` fields. Verification is Ed25519-only and rejects unknown, revoked,
unpinned, out-of-validity, wrong-publisher, malformed, or invalid signatures.

The trusted key registry is supplied by the operator and must be provisioned
out-of-band with exchange publisher public keys. A successful signature proves
that the manifest bytes were signed by the private key corresponding to the
configured public key. It does **not** prove that the key registry itself is
authentic, that the exchange published the data, or that the calendar is
complete/licensed. Until official exchange keys are independently obtained,
pinned, and governed, fixtures and caller-provided keys are test infrastructure
only. The pipeline remains research-only and never enables live trading.
