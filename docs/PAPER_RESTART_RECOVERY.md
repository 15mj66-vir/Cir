# Paper Restart Recovery Inspection V1

## Purpose

`inspect_paper_recovery` checks persisted paper-accounting, lifecycle-approval,
kill-switch and audit state after a process restart. It is a read-only
inspection; it never posts a fill, changes an approval claim, clears a kill
switch, closes a position, or submits a broker order.

## Outcomes

- `READY`: accounting reconciles, no approval claim is unresolved, the audit
  chain verifies, and the kill switch is ARMED.
- `RECOVERY_REQUIRED`: evidence is internally consistent, but the kill switch
  remains latched BLOCKED. Recovery still requires the existing explicit,
  healthy-monitor plus YES procedure.
- `BLOCKED`: accounting mismatch, unresolved IN_PROGRESS approval, invalid
  audit chain, or missing audit configuration prevents restart clearance.

## Crash-window handling

An entry approval is first stored as `IN_PROGRESS`, then a simulated fill is
posted to the accounting ledger, then the claim is marked `CONSUMED`. A process
crash can occur between those operations. An `IN_PROGRESS` claim is therefore
ambiguous: the inspector does not assume the fill was or was not posted, and
does not automatically release or consume the claim. It reports the request ID
for manual reconciliation against accounting and audit evidence.

## Usage

```python
from akhand_arth.paper_recovery import inspect_paper_recovery

report = inspect_paper_recovery(
    accounting=accounting_ledger,
    kill_switch=kill_switch_controller,
    audit_trail=audit_trail,
)
if report.status != "READY":
    # Keep new paper entries disabled and investigate report.errors.
    ...
```

## Validation scope

The integration tests cover clean restart, a persisted IN_PROGRESS claim,
accounting cash drift, audit-payload tampering, a latched kill switch and
missing audit configuration. These checks use local SQLite files and
caller-created paper evidence only. They do not establish live-market,
broker, or real-order safety.
