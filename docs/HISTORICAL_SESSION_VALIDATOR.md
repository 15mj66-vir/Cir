# Historical Session Coverage Validator V1

The session validator checks historical bar timestamps against an explicit
schedule supplied by the caller. It does not fetch or infer exchange calendars,
holiday lists, special sessions, or instrument-specific trading hours.

## Contract

- Session start/end timestamps must be timezone-aware; end is exclusive.
- Sessions must not overlap.
- Session duration must divide evenly by the requested bar interval.
- Observed timestamps must be timezone-aware.
- Duplicate, unordered, and out-of-session bars are reported.
- Missing expected timestamps are reported; the validator never fabricates bars.
- `ready` is true only when all expected timestamps are present and no
  duplicate, ordering, or out-of-session issue exists.

## Production boundary

A trusted exchange-calendar provider or manually verified calendar adapter must
supply the sessions. Until that source is configured and its holiday/special
session coverage is tested, this module is only a generic schedule validator.
It does not certify NSE, BSE, MCX, or any other exchange calendar.

The validator is independent of broker execution and remains paper/research-only.
