# Cost-Aware Position Sizing

`build_cost_aware_risk_request` is the single composition boundary between dated
instrument metadata, transaction-cost assumptions and the deterministic risk
engine.

## Included in the planned-risk ceiling

- Brokerage for entry and exit, including GST on brokerage.
- Buy-side and sell-side taxes supplied in the dated cost schedule.
- Exchange/regulatory charges and GST on those charges.
- Estimated bid/ask spread crossing cost on both sides.
- Estimated slippage on both sides.
- Instrument lot multiplier, lot-size match and tick-size alignment.

The cost schedule's `spread_rate` is the estimated half-spread as a fraction
of price on each side. `slippage_rate` is separately estimated per side. Both
are additive and must be calibrated from actual broker fills; avoid double
counting if a broker-provided slippage figure already includes spread.

## Fail-closed input rules

- The instrument master must be dated for the sizing date.
- Cost schedule may be at most seven calendar days old by default.
- Future-dated cost schedules, unknown instruments, expired contracts,
  mismatched lots and off-tick prices are rejected.
- A missing/invalid cost or instrument input must not be replaced with zero.
- The module only constructs a risk request; `evaluate_risk` still applies
  the 0.5% per-trade planned-risk ceiling. It does not submit orders.

Rates in `config/costs.example.json` are illustrative only, not a live
broker tariff. Replace them with the user's verified, current broker schedule
before paper validation. Actual fills and contract-note charges must later be
reconciled against estimates; planned risk is not a guarantee of realized loss.
