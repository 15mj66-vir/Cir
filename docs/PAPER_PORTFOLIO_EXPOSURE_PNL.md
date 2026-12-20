# Paper Portfolio Exposure and P&L

The paper portfolio valuation module accepts explicit position marks with source, timezone-aware observation time, currency, contract multiplier, and estimated entry/exit cost per unit.

- Market value and P&L are calculated per currency; currencies are never silently combined.
- Long and short positions use signed market value and direction-aware P&L.
- Realized and unrealized gross P&L are reported separately.
- Estimated costs are explicitly labeled estimates and deducted separately.
- Missing or stale marks make the report incomplete; the module does not invent a mark or P&L.
- A mark is required to value a position; an already closed position still needs a mark record for its realized P&L cost assumptions and currency/multiplier metadata.

## Scope and limitations

This is a paper valuation layer, not a broker ledger, tax calculator, exchange settlement statement, margin engine, or live market-data connector. Contract multiplier, currency, source and costs must be supplied by a validated instrument master/market-data adapter. Costs are simplified per-unit estimates; real Indian-market brokerage, STT, exchange charges, GST, stamp duty, SEBI fees, slippage and funding need a separately validated contract-aware calculator. Multi-currency totals are not consolidated without an explicit FX source and timestamp. Stale/missing quotes remain unvalued. No live trading is enabled.
