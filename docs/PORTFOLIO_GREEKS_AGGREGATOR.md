# Portfolio Greeks Aggregator

## Purpose
Aggregate model-based Greeks across multi-leg option portfolios using signed
position quantity and contract multiplier. Report both net and gross exposures
for price, Delta, Gamma, Theta, Vega, Rho and higher-order Greeks (Vanna,
Volga/Vomma, Charm, Veta, Color, Speed, Zomma, Ultima, Dual Delta and Dual
Gamma).

## Safety and data quality
- Every position must include an instrument identifier, source name and
  timezone-aware market-data observation timestamp.
- Aggregation fails closed for stale quotes (30 seconds by default), future
  timestamps, missing provenance, invalid model inputs or non-finite outputs.
- Net exposure is the signed sum; gross exposure is the sum of absolute
  per-position exposures. Gross is not a margin estimate.
- Scenario P&L uses full BSM repricing for spot, volatility and elapsed-time
  shocks; it is not a guarantee of realized P&L.

## Important limitations
The current model is European Black-Scholes-Merton. It does not yet model
Indian contract calendars, discrete dividends, American exercise, volatility
surface/skew dynamics, broker SPAN/Exposure margin, transaction costs, market
impact, liquidity, early assignment or gap risk. Live use requires verified
exchange/broker contract metadata, synchronized quotes, independent model
validation and a separate risk-control approval path. No live order capability
is enabled by this module.
