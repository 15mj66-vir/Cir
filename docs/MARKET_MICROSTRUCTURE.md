# Market Microstructure Foundation

## Scope
Provider-neutral validated contracts for instruments, trades, quotes and depth snapshots; deterministic replay; and descriptive calculations over supplied events.

## Event provenance and timestamps
Each event carries instrument, venue, source identifier, per-source sequence identifier, event time, receive time, schema version and provenance. Timestamps must be timezone-aware and receive time cannot precede event time. Sequence identifiers are unique within a source/instrument/venue stream during replay.

## Validation
- Prices and trade quantities must be positive.
- Displayed depth quantities may be zero but cannot be negative.
- Quotes and best depth levels cannot be crossed.
- Bid depth is descending; ask depth is ascending.
- Replay sorts by event time, then sequence ID and source ID.
- Duplicate source sequence identifiers are rejected.

## Initial descriptive metrics
- Absolute and relative quoted spread.
- Top-N displayed depth imbalance, returning None when total displayed quantity is zero.
- Trade count per caller-supplied time window.
- Non-annualized root-sum-square log-return volatility proxy for one instrument.

These metrics describe the supplied sample only. They are not trade signals, forecasts, annualized volatility estimates, or proof of institutional activity.

## Data and licensing boundary
Fixtures labelled synthetic are generated test data, not exchange observations. These contracts do not connect to NSE, BSE or MCX and do not imply access to full order-book or institutional order-flow data. Live/vendor feeds require separate authentication, licensing, freshness checks and reconciliation.

## Not included
No broker adapter, order placement, strategy signal, live trading, or claim of predictive performance is included.
