# Integrated Option Strategy Analysis

The strategy analyzer links expiry payoff legs to sourced market-data positions.
It validates instrument kind, strike, signed quantity and multiplier before
producing a combined analysis.

Outputs:
- Expiry payoff curve over supplied underlying prices.
- Grid-interpolated breakeven estimates over an explicit bounded interval.
- Portfolio net/gross first-, second- and higher-order Greeks.
- Full BSM repriced scenario P&L for supplied spot, volatility and time shocks.

The caller must supply one position per payoff leg. Market-data freshness and
provenance checks are inherited from the portfolio aggregator. This is not
broker margin, execution cost, a live quote service, or an order pathway.
Breakevens are grid estimates; increase the search resolution or use a root
solver before using them for precision-critical reporting.
