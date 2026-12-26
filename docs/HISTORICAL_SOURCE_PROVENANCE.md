# Historical Source Provenance and Integrity

## Purpose

Verify that supplied historical-data bytes match a caller-provided SHA-256
digest and byte count, while requiring a minimum set of provenance metadata.

## Manifest fields

- Provider label, instrument ID, timeframe and session ID.
- Schema version and timezone-aware retrieval timestamp.
- Record count, byte size and SHA-256 digest.

The validator returns actual and expected digests, size comparisons, a
deterministic provenance ID, and a verified/mismatch result.

## Security boundary

A SHA-256 match proves byte consistency with the digest supplied in the
manifest. It does not prove who created the manifest, authenticate the data
provider, establish that the data is complete or correct, or validate the
record count against a file-specific parser. A malicious or incorrect source
can supply both altered bytes and a matching digest.

Provider authentication requires a separate trusted signature/key or
authenticated transport and key-rotation policy. This module does not implement
those mechanisms. The caller must preserve the original artifact and manifest
together and independently validate exchange/session, schema and market-data
semantics.

## Safety

Research-only integrity verification. No network calls, credential handling,
broker access, forecasts, signals, strategy ranking, promotion, orders or live
execution. Synthetic fixtures do not certify real provider data.
