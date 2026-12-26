# Canonical Historical Artifact Parser and Lineage Binding

## Scope
This first adapter accepts one strict UTF-8 CSV representation with this exact
header and order:

`timestamp,session_id,is_complete,open,high,low,close,volume`

Timestamps must be ISO-8601 and timezone-aware. `is_complete` must be exactly
`true` or `false`. OHLCV values must be finite and non-negative; volume must
be an integer. Every row must belong to the single session named by the source
manifest. Blank rows, duplicate headers, extra/missing columns, malformed
records, digest/size mismatches and record-count mismatches fail closed.

## Lineage
`parse_and_bind_canonical_ohlcv_csv` first verifies the exact bytes against
the supplied manifest, then parses those same bytes. The deterministic lineage
ID binds the artifact SHA-256, parser version, schema version, canonical column
set and parsed records. Consumers should use the returned `bars`, not an
independently supplied bar list, when establishing byte-to-record lineage.

## Limits
This is not a vendor-format autodetector and does not fetch data. Vendor
adapters must normalize to this documented schema. A manifest is caller
supplied; a matching hash does not authenticate the provider, manifest,
transport, license, market truth or completeness. This module does not yet
change the existing certification API or authorize portfolio calculations.
Research-only; no network, broker, credentials, orders or live execution.
