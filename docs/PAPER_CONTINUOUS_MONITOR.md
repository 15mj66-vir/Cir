# Paper continuous portfolio monitor

`PaperContinuousMonitor` evaluates each newly captured paper risk dashboard,
persists the health observation in SQLite and records status transitions.

## Health states

- **HEALTHY**: accounting reconciled, primary risk gate and Risk Guardian
  allowed, and no configured monitoring warning is active.
- **WARNING**: no blocking risk state, but drawdown has entered its warning
  band, cash reserve is below the configured floor, utilization is above its
  monitoring threshold, or dashboard warnings exist.
- **BLOCKED**: accounting is unreconciled, either risk gate blocks, or the
  emergency drawdown threshold is reached.

Defaults are a 1.0% drawdown warning, 1.5% emergency drawdown threshold, 10%
minimum cash fraction and 90% utilization warning threshold. These are
monitoring thresholds; the 1.5% drawdown is not a guaranteed maximum loss.

## Persistence and audit

Every check stores its UTC timestamp, status, metrics and alerts. A separate
transition journal records initial state and changes between HEALTHY, WARNING
and BLOCKED. Repeated observations with unchanged status remain in the report
history but do not create duplicate transition events. Monitor reports can
also be anchored in the existing SHA-256 paper audit chain.

## Operational boundary

The monitor is passive and caller-driven. The application must invoke
`evaluate()` after each trusted dashboard/equity observation. This module does
not create a background scheduler, fetch prices, generate missing marks, send
notifications to external services, modify positions, close trades or submit
orders. An alert is evidence for the application/operator; it is not a kill
switch. Paper-only operation and explicit YES/NO approval remain unchanged.
