# Quote Quality, Visible Depth and Slippage Gate

The `execution_quality` module evaluates a supplied quote snapshot before an
order is eligible for routing. It is a deterministic gate, not a market-data
feed and not a broker order sender.

Checks include:

- timezone-aware quote timestamps and maximum quote age;
- valid, uncrossed best bid/ask and ordered depth levels;
- maximum quoted spread in basis points;
- minimum top-of-book quantity;
- visible depth sufficient for the requested quantity;
- side-aware visible-book VWAP against the supplied reference price;
- maximum estimated slippage in basis points.

The decision carries the quote sequence for audit/provenance. Missing depth or
an insufficient visible book denies the order. A quote is not considered
executable merely because a last-traded price exists.

## Important limitations

Visible-book VWAP is an estimate, not a fill guarantee. It does not model queue
priority, hidden liquidity, cancellations, latency between snapshot and order
arrival, market impact beyond supplied levels, exchange throttles, price bands,
or broker routing behavior. A live adapter must bind the quote sequence and
freshness to the actual order decision, enforce price collars, and compare
subsequent broker fills with this estimate. The configured thresholds must be
instrument/segment/liquidity-specific and empirically validated; the defaults
are not universal trading recommendations.
