# Portfolio Engine — Phase 1 Implementation

## Approved configuration
- Capital: INR 2,000,000 (paper only)
- Coverage: India indices, MCX commodity futures, USD/INR and global index/volatility references
- Frequency: daily historical bars
- Options risk: full Greeks is a required downstream milestone
- Human approval: YES/NO required for every proposed trade
- Execution: paper only; this package has no broker-order methods

Risk controls: normal planned risk 0.5% (INR 10,000), exceptional planned risk 1% (INR 20,000), emergency loss-control trigger 1.5% (INR 30,000). The emergency trigger is not a guaranteed maximum loss.

## Implemented in this phase
1. Provider-neutral daily bar contract with currency-to-INR conversion factor, provenance/source, entitlement and adjusted-price flags.
2. CSV importer and SQLite daily-bar store.
3. Instrument universe for NIFTY, BANKNIFTY, FINNIFTY, SENSEX, GOLD, SILVER, CRUDEOIL, USDINR, SPX, NASDAQ100, DJI, DAX, FTSE100, NIKKEI225, HANGSENG and VIX.
4. Simple/log daily returns, Pearson/Spearman correlation, rolling correlation, sample covariance and EWMA covariance.
5. Long-only, fully-invested, maximum-weight-constrained minimum-variance optimizer with diagonal shrinkage, positive-semidefinite covariance validation and projected-gradient solver.
6. Integrated `run_daily_portfolio_research` pipeline: eligible data -> returns -> correlation/covariance -> constrained allocation -> immutable research snapshot.
7. End-to-end tests for the integrated pipeline and insufficient-history fail-closed behavior.
6. Unit tests for configuration, coverage, ingestion, entitlement filtering, currency conversion, correlation and allocation constraints.

## Data contract
CSV columns:
`date,symbol,close,currency,fx_to_inr,source,entitlement_verified,adjusted`

- One row per instrument per session date.
- `close` must be a positive, adjusted close or documented settlement mark.
- `fx_to_inr` is the INR conversion multiplier for one unit of quote currency on that valuation date; use 1 for INR instruments.
- Global index observations must be aligned to a documented common valuation cut-off before cross-market correlation is interpreted.
- Futures must be represented by dated contracts or a documented roll-adjusted series; never silently stitch contracts.
- VIX and index levels are risk references, not directly tradable holdings.
- Unentitled or unadjusted observations are excluded by default.
- Do not use synthetic fixtures as evidence of a market edge.

## Important limitations
- No live NSE/BSE/MCX/Dhan/global feed has been authenticated or connected in this environment. The Dhan historical connector is implemented but tested only with fake transport.
- No exchange data licence or Dhan Data API entitlement is asserted. Dhan connector entitlement defaults to false and must be enabled only after account-side verification.
- The daily importer does not infer missing sessions or forward-fill prices. Complete session coverage is only proven when a dated venue-specific calendar is supplied to the validator.
- Options-chain history, expired contracts and historical option quotes are not implemented here.
- Greeks and dynamic hedge execution are downstream milestones; no orders can be sent from this package.
- The optimizer is long-only and uses estimated covariance; it is not a return forecast or a profit guarantee.
- Pairwise correlation and complete-case covariance may have different observation counts; always report the sample window.
- Dhan daily history currently covers only its documented supported Indian segments. Global indices/FX/other asset classes need separately licensed adapters; the all-market scope is not complete.
- Production release requires a current broker security master, account-side entitlement verification, point-in-time FX, corporate-action policy for cash equities, dated contract handling, venue calendars, out-of-sample validation and independent review.

## Integration API

```python
from akhand_arth.portfolio import DailyBar, run_daily_portfolio_research

snapshot = run_daily_portfolio_research(
    daily_bars,
    symbols=("NIFTY", "BANKNIFTY"),
    max_weight=0.50,
)
print(snapshot.correlation.rolling_pearson)
print(snapshot.allocation.weights)
```

The integration returns research outputs only. It does not submit trades, bypass the YES/NO approval gate, or create a live broker session.

## Run
```bash
pip install -e ".[dev]"
pytest tests/test_portfolio_engine.py tests/test_portfolio_history.py
```

## Acceptance gates
- Configuration rejects live mode and missing approval.
- Historical bars require unique date/symbol keys and positive price/FX.
- Returns are calculated after conversion to INR.
- Entitlement and adjusted-price filters fail closed by default.
- Correlation requires the configured minimum common observations.
- Optimizer weights are non-negative, sum to one and respect maximum weight.
- No synthetic fixture or illustrative result is represented as live market evidence.
