# Paper asset and sector attribution

`build_paper_attribution` converts a reconciled paper-account snapshot into
asset-level and sector-level marked exposure and P&L attribution.

## Asset attribution

For every asset represented in open positions or realized/unrealized P&L, the
report provides total P&L as realized plus unrealized P&L. The accounting
snapshot separately exposes market value, weighted average cost, realized P&L
and unrealized P&L by asset.

## Sector attribution

The caller must supply an explicit `asset_to_sector` mapping. Missing mappings
are rejected rather than silently grouped into an unknown sector. Sector
records include member assets, market value, exposure as a fraction of total
equity, realized P&L, unrealized P&L and total P&L.

## Controls and limitations

- Attribution should be run only from an accounting snapshot whose
  `PaperAccountingLedger.reconcile()` result is clean.
- Sector classification is caller-supplied; no external classification is
  guessed or fetched.
- Exposure fractions use total account equity and may be negative only if
  upstream data is corrupt; the accounting ledger currently supports
  long-only positions.
- This is paper research attribution, not broker statement reconciliation or
  a tax report.
