# Exchange Calendar Import and Session Provider V1

## Scope

`exchange_calendar_store.py` imports caller-supplied calendar CSV data and
returns explicit `TradingSession` windows to the historical session validator.
It supports the exchange identifiers NSE, BSE and MCX, with a caller-supplied
segment code. One import is restricted to one exchange/segment.

Required columns:

`exchange,segment,session_date,status,session_start,session_end`

- `OPEN` rows require timezone-aware ISO-8601 start/end timestamps.
- `CLOSED` rows must have empty session times.
- Dates must be contiguous, unique and strictly increasing; every date in the
  declared file range must have an explicit OPEN or CLOSED row, including
  weekends and holidays, so an omitted date cannot silently look like a closure.
- Overnight windows are supported when explicitly specified, including
  commodity sessions that end on the following calendar date.
- Dataset source bytes are stored and SHA-256 verified on read.
- Imports are append-only; duplicate dataset fingerprints are rejected.

## Verification gate

Every import records source name and source reference. A calendar marked
`verified` also requires a reviewer identity and timezone-aware verification
timestamp. Signal-coverage loading rejects `unverified` calendars by default.
The reviewer attestation is a governance record, not cryptographic proof that
the source is an official exchange publication.

## Production boundary

This module does not download calendars, independently authenticate source
websites, infer holidays, or certify NSE/BSE/MCX session times. Before a
calendar is used for production signals, the operator must verify the source
against the relevant exchange's official notices, including holidays,
special sessions, Muhurat sessions, instrument-specific schedules, and
subsequent corrections. Re-import corrected calendars as new immutable datasets.

This adapter supplies sessions to `validate_session_coverage`; it does not
place orders, connect to brokers, or enable live execution.
