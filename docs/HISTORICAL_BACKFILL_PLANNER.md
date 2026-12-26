# Calendar-Aware Historical Backfill Planner V1

The planner consumes explicit `TradingSession` windows and a read-only
historical-bar store. It builds the expected timestamp grid only inside those
windows, then compares it with the selected instrument/source history.

## Guarantees

- Holidays, weekends, lunch breaks and closed-market intervals are excluded
  when they are absent from the supplied open-session schedule.
- The planner does not infer exchange hours or calendars.
- Source identity is mandatory; bars from a different vendor are not treated
  as present for the selected source.
- Existing timestamps are parsed and must be timezone-aware.
- Missing bars are grouped into contiguous inclusive backfill windows.
- Expected-bar and missing-bar limits prevent unbounded planning.
- The result is a plan only; no provider download, file mutation, or order
  submission occurs.

## Production boundary

Only pass sessions loaded from a calendar dataset whose provenance and
verification were independently checked. A calendar omission can otherwise
make a real trading session invisible to the backfill planner. This module
does not authenticate providers, download historical data, or repair gaps.
