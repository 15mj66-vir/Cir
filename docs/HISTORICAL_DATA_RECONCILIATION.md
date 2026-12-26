# Historical Data Reconciliation Engine

## Purpose

Compare timestamp-aligned OHLCV records across two or more named sources.
The engine reports missing timestamps, duplicate rows, malformed values and
cross-source numeric conflicts. It does not select a canonical source, average
prices, overwrite data or silently repair discrepancies.

## Comparison contract

- Source identifiers must be non-empty canonical strings with no leading or trailing whitespace.
- Timestamp values must be timezone-aware ISO-8601 strings and are normalized
  to UTC for alignment.
- OHLCV values must be finite numeric values representable by the engine's numeric type; oversized integers are reported as invalid rather than crashing reconciliation.
- All timestamps observed in any source are included in the comparison.
- Missing records are reported per timestamp and source.
- Per-field conflicts are reported when the cross-source spread exceeds the
  caller-supplied absolute tolerance.
- Tolerance is expressed in the same units as the compared field. Do not use
  one tolerance blindly across price and volume fields.
- Duplicate timestamps within a source and malformed rows/values are reported
  as issues requiring review.

## Limitations

This is a comparison engine, not a data-quality or authenticity authority.
It does not validate exchange calendars, symbol mappings, corporate actions,
futures rolls, feed entitlements, source signatures or provider trust. It also
does not prove that two agreeing sources are correct. The caller must align
instrument, timeframe, session, adjustment policy and schema before comparing.
A source-specific canonicalization policy requires separately governed rules
and explicit approval.

## Safety

Research-only. No network access, credentials, broker integration, orders,
forecasting, signals, strategy ranking, promotion or live execution. Conflicts
remain visible and are never auto-corrected.
