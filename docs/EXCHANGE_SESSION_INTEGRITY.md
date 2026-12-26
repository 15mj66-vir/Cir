# Exchange Session Integrity Validator

## Purpose

Validate that each historical bar interval falls inside an explicitly supplied
exchange/segment session and does not overlap a scheduled break.

## Calendar contract

The caller supplies session records with:
- Stable session ID, exchange and segment.
- Timezone-aware ISO-8601 open and close timestamps.
- Optional timezone-aware break start/end pairs.

A bar timestamp represents the bar start. The validator checks the full
bar interval against session bounds and break windows. Duplicate session IDs,
invalid windows, overlapping breaks and malformed calendar records are rejected.

## Scope and limitations

This is a calendar-consumer, not a calendar provider. It does not infer NSE,
BSE or MCX hours, holidays, special sessions, auctions, expiry-day changes or
historical schedule revisions. The caller must supply an authoritative,
versioned calendar appropriate to the instrument, exchange, segment and date.
The validator does not authenticate calendar provenance. Bars crossing breaks
or session boundaries are rejected.

## Safety

Research-only structural validation. No network calls, data fetching, broker
access, forecasts, trade signals, ranking, promotion, order placement or live
execution. Synthetic test fixtures do not certify any real exchange calendar.
