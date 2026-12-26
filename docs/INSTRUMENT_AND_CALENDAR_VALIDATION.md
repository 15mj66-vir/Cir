# Instrument master and exchange calendar validation

## Instrument master

The existing `InstrumentMaster` imports a dated CSV with instrument ID, venue,
segment, lot size, tick size and optional expiry. It rejects duplicate IDs,
invalid lot/tick values, expired derivatives, stale master dates, index direct
trading, lot-size mismatches and prices that do not align to the instrument tick.

Use an official exchange or broker instrument file and record its actual source
and effective date. A filename or user-entered source label is not proof of
entitlement or freshness.

## Market calendar

`MarketCalendar` requires explicit rows for each venue/date in a declared
coverage range. Both open and closed days must be supplied. It does not infer
weekends, holidays, special sessions, pre-open windows or trading hours.

CSV columns:

```csv
session_date,venue,status,timezone_name,open_time,close_time,session_type
2026-12-27,NSE,closed,Asia/Kolkata,,,holiday
2026-12-28,NSE,open,Asia/Kolkata,09:15,15:30,regular
```

- `status` is `open` or `closed`.
- Open sessions require local `HH:MM` open and close times.
- Closed sessions must have empty open/close fields.
- `timezone_name` must be an IANA timezone such as `Asia/Kolkata`.
- Every venue/date can appear only once.
- A timestamp must be timezone-aware and fall inside the explicit session.
- Missing calendar rows, dates outside coverage, and unverified calendar
  entitlement fail closed.
- Session close is exclusive; the opening instant is inclusive.

## Integration boundary

These modules validate supplied reference data; they do not fetch exchange
instrument masters or official holiday files. Production signal eligibility
must require a current instrument master, an entitled calendar covering the
requested session, validated historical/live market data, and the strategy's
own freshness and corporate-action checks. Paper-only execution remains the
only supported execution mode in this stage.
