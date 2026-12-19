# Market Microstructure Foundation

## Scope
This phase introduces provider-neutral, validated Python contracts for instruments, trades, quotes and depth snapshots, plus deterministic replay of recorded event windows.

## Event provenance and timestamps
Every event carries an instrument, venue, source identifier, per-source sequence identifier, event time, receive time, schema version and provenance label. Timestamps must be timezone-aware; receive time cannot precede event time. Sequence identifiers are unique within a source/instrument/venue stream during replay.

## Validation
- Prices and trade quantities must be positive.
- Displayed depth quantities may be zero but cannot be negative.
- Quotes and best depth levels cannot be crossed.
- Bid depth is descending; ask depth is ascending.
- Replay sorts by event time, then sequence ID and source ID for deterministic tie-breaking.
- Duplicate source sequence identifiers are rejected rather than silently deduplicated.

## Data and licensing boundary
Fixtures marked `synthetic` are generated test data, not exchange observations. These contracts do not connect to NSE, BSE or MCX and do not imply access to full order-book or institutional order-flow data. Live/vendor feeds require separate authentication, licensing, freshness checks and reconciliation.

## Not included
No broker adapter, order placement, strategy signal, live trading, or claim of predictive performance is included in this foundation.
