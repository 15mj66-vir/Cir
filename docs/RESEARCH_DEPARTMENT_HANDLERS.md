# First Research Department Handlers

This module adds deterministic, first-pass handlers for three departments:

1. **Market Intelligence** validates caller-supplied OHLCV bars, checks timestamp ordering and freshness, and calculates an SMA20, latest one-bar return and latest-volume/reference-volume ratio when enough data is present.
2. **Quant Research** maps the market finding to a transparent scenario label. Its signed research score is a rule label (-1, 0, +1), not a probability, expected return, or calibrated edge.
3. **Risk Guardian** checks data freshness, abstentions, instrument consistency and source-reference continuity. If a risk request is supplied, it calls the deterministic risk engine, which enforces the existing maximum 0.5% planned risk fraction and requires estimated costs.

## Dispatcher registration

Call `research_handler_registry()` to obtain the three named handlers for `DepartmentDispatcher`. The handlers are registered as `market-intelligence`, `quant-research` and `risk-guardian`. The task payload for Quant Research must include a serialized `market_finding`; the Risk Guardian payload must include both `market_finding` and `quant_finding`, plus a valid `risk_request`.

## Input contract

Market Intelligence accepts:

- `instrument`, `timeframe`, `source_ref`
- 2–5,000 timezone-aware, strictly chronological OHLCV bars
- Positive prices, internally consistent high/low values and non-negative volume

At least 20 bars are required for the SMA20 rule. Stale or insufficient data causes an abstention rather than a directional classification.

Quant Research accepts a serialized `market_finding`. Risk Guardian accepts both `market_finding` and `quant_finding`, plus an optional serialized `risk_request`.

## Safety and current limitations

- The handlers consume only the market data explicitly supplied in the task payload. They do not fetch live NSE/BSE/MCX feeds.
- The current rules are simple transparent baselines, not institutional alpha, statistical forecasting, or calibrated probabilities.
- Source references are carried through the findings; the handlers do not independently verify the upstream source provider.
- Risk Guardian can return only `veto` or `review_required`. A passing review is **not** execution authorization.
- Human YES/NO approval, proposal hash verification, the paper broker's independent risk/quality gates and kill switch remain mandatory.
- No broker adapter, live order path, background scheduler, or autonomous trade execution is introduced.
