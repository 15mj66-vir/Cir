# Paper Kill-Switch & Recovery Controller

## Purpose

The controller is a persistent, paper-only safety latch between the continuous
portfolio monitor and any future paper-entry workflow.

## Behavior

- A `BLOCKED` monitor report latches the controller to `BLOCKED`.
- While latched, new paper entries are disallowed.
- The latch survives process restarts in SQLite.
- Caller-supplied open-position marks and stop levels are checked. A mark at
  or below a long-position stop creates an exit proposal at the stop reference.
- Exit proposals are explicitly `PROPOSED_NOT_EXECUTED`. They do not close a
  position, create a fill, or claim a price was achieved.
- A healthy monitor observation does not clear the latch.
- Recovery requires both a `HEALTHY` monitor report and an explicit `YES`
  approval. `NO`, warning, blocked, or missing approval keeps the latch set.
- Events can be copied into `PaperAuditTrail` for hash-chained evidence.

## Safety boundaries

Paper-only. No broker connection, live order submission, live market-data
fetch, position mutation, or automatic exit fill. Marks and stops are supplied
by the caller. The stop reference is not a guaranteed execution price; gaps,
slippage, liquidity and costs can produce different outcomes in real markets.
This module is an advisory control and must not be represented as a loss cap.

## Minimal usage

```python
from akhand_arth.paper_kill_switch import (
    PaperKillSwitchController,
    PaperPositionRiskInput,
)

controller = PaperKillSwitchController("state/kill-switch.sqlite")
result = controller.evaluate(
    monitor_report,
    event_id="monitor-check-2026-12-26T10:00Z",
    positions=(
        PaperPositionRiskInput("position-1", "NIFTY", 25, 99.0, 100.0),
    ),
)
# result.new_entries_allowed is False after a BLOCKED report.
# result.exit_proposals are review-only; nothing has been executed.
```
