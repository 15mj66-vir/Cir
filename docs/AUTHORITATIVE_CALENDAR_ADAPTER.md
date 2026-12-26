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
