# Market-data to risk-readiness gate

`evaluate_market_pipeline` connects the existing FeedRouter, data-quality checks,
microstructure features, completed-bar regime classifier, and deterministic risk
calculator.

## Fail-closed sequence

1. Route events for the requested venue and instrument.
2. Reject the entire window if entitlement, provenance, freshness, event identity,
   sequence continuity, or book quality fails.
3. Require at least two depth snapshots before calculating microstructure features.
4. Require enough completed bars to classify the regime.
5. Only then evaluate the independently supplied risk request.

The result is advisory risk readiness only. It is not a trading signal, a proposal,
human approval, or an order. A clean data window does not establish predictive edge.
No broker API is called. Synthetic/unlicensed feeds remain rejected by default.
