# Index Derivatives Hybrid Algo — Paper MVP

**Product:** अखंड अर्थ परम AI ट्रेडिंग इंटेलिजेंस हब  
**Scope:** NSE index derivatives only for this vertical slice; NIFTY and BANKNIFTY are initial underlyings.  
**Mode:** paper only. No live broker routes or live-order authorization are introduced by this specification.  
**Capital:** INR 20,00,000 simulated.  
**Per-trade planned-risk ceiling:** 0.5% = INR 10,000 including estimated charges and slippage. This is not a guarantee of realized maximum loss.

## 1. Build boundary

Reuse the existing `bars.py`, `market_data.py`, `data_quality.py`, `instruments.py`, `indicators.py`, `strategies.py`, `builder.py`, `backtest.py`, `options.py`, `risk.py`, `approval_gate.py`, `paper.py`, `store.py`, and `audit.py`. Do not create a parallel trading application or duplicate risk/approval logic.

Initial vertical slice:
1. Index underlying and derivative contract master with effective dates.
2. Validated OHLCV bars and option quote/chain snapshots with source/time provenance.
3. Regime-aware hybrid strategy selector.
4. Deterministic option/futures payoff, Greeks and cost-aware risk sizing.
5. Chronological backtest and walk-forward evaluation.
6. Human YES/NO gated paper proposal and simulated execution.
7. Persistent order/position state, kill switch and audit trail.

## 2. Hybrid selection policy

The selector may rank candidates, but it cannot relax data, risk, approval, liquidity or instrument eligibility gates. It must be able to return NO TRADE.

- **Trend regime:** trend pullback + VWAP/EMA alignment; evaluate defined-risk debit verticals or futures only when the instrument profile permits.
- **Range regime:** mean-reversion signals with strict invalidation; evaluate defined-risk credit/debit structures only after option-chain liquidity and payoff checks.
- **Volatility expansion:** breakout/retest + realized-volatility expansion; prefer defined-risk structures where spread width and costs are acceptable.
- **Liquidity sweep:** require reclaim/failed-break confirmation; no signal from a wick alone.
- **Neutral/unknown/stale regime:** abstain.

Initial candidate strategy families are hypotheses, not proven edges: (a) trend pullback, (b) liquidity sweep/reclaim, (c) breakout-retest, (d) opening-range breakout, (e) VWAP trend, (f) defined-risk debit spread, (g) defined-risk credit spread. Add candidates through the open strategy registry with provenance, version and explicit test status; no fixed strategy-count ceiling.

## 3. Data contract / schema requirements

Every record must carry:
- `venue`, `segment`, `underlying`, `instrument_id`, `symbol`, `instrument_type`
- `expiry`, `strike`, `option_type`, `lot_size`, `tick_size`, `effective_from`, `effective_to`
- `event_time`, `received_at`, `source_id`, `source_type`, `entitlement_status`, `quality_flags`
- OHLCV fields for bars; bid/ask prices and quantities, last price, volume, OI and change-in-OI for derivative snapshots where actually supplied.
- Greeks/IV must include model version, rates/dividend assumptions, time-to-expiry convention and calculation timestamp. Model estimates must not be mislabeled as exchange-published values.

Use decimal-safe numeric handling for money/price/quantity where practical. Reject unknown contract terms, stale snapshots, crossed/empty quotes, missing timestamps, non-monotonic bars, and unlicensed/unverified feeds.

## 4. Signal and proposal lifecycle

`Market data -> quality/entitlement gate -> features/regime -> candidate generation -> independent review -> deterministic risk guardian -> proposal hash -> human YES/NO -> paper broker -> fill/position reconciliation -> audit`.

A proposal must include:
- strategy ID/version and parameters
- underlying and exact contract IDs/expiry/strike/right for every leg
- side, quantity/lots, entry type/limit, invalidation, stop/exit policy and expiry time
- max payoff loss, break-even(s), Greeks, estimated fees/taxes/slippage and liquidity snapshot
- planned risk in INR and percent, risk decision/reasons, source timestamps and evidence references.

Every entry requires a fresh, explicit YES/NO approval bound to the complete proposal hash. NO, timeout, stale proposal, changed contract/price/size, failed risk check, Risk Guardian veto/unavailable state or kill switch means no order.

## 5. Risk policy

- Simulated capital: INR 20,00,000.
- Maximum planned risk per trade: INR 10,000 (0.5%) inclusive of estimated costs.
- Risk is based on defined maximum loss for option spreads where contract mechanics allow; futures sizing uses entry-to-invalidation distance plus conservative costs.
- Reject any candidate whose minimum tradable lot exceeds the planned ceiling.
- Apply portfolio open-risk, daily-loss, max-position, margin, liquidity and correlated-underlying controls.
- Do not assume stop orders guarantee execution; gaps, spread widening, partial fills and outages can exceed planned risk.
- Independent Risk Guardian has veto authority; ordinary strategy/LLM agents cannot override it.
- Paper-only mode is enforced at API and broker adapter boundaries. 
- Index paper approvals, orders, positions, realized PnL and kill-switch state are persisted through a versioned SQLite ledger when `state_path` is configured; restore rejects corrupt state, a mismatched capital setting, or inconsistent order/position records.

## 6. Backtest protocol

- Use point-in-time instrument/expiry/lot-size/tick-size histories and point-in-time index constituents where relevant.
- Separate chronological train, validation and untouched test windows; use walk-forward folds.
- No look-ahead: signals use completed bars/snapshots only; execution begins no earlier than the next eligible quote/bar.
- Model bid/ask, brokerage, taxes, exchange charges, slippage, partial fills, liquidity limits, expiry, settlement and contract changes.
- Report net expectancy, profit factor, max drawdown, tail loss, trade count, exposure, turnover, cost share, capacity and stability by regime/expiry/instrument.
- Include failed, inconclusive and blocked runs; win rate alone is not evidence of an edge.
- Freeze data, code, config, seed and strategy version in a deterministic run manifest.

## 7. Paper execution and safety acceptance tests

1. Missing/stale/unentitled data -> reject.
2. Unknown/expired contract or incorrect lot/tick size -> reject.
3. Risk cost missing or estimated planned loss > INR 10,000 -> reject.
4. Risk Guardian veto or unavailable -> reject.
5. No human decision, explicit NO, expired approval or mismatched proposal hash -> reject.
6. YES for exact fresh proposal -> paper execution only.
7. Partial fill, cancel/replace, gap through stop, stop trigger, expiry and restart recovery are reconciled and audited.
8. Kill switch blocks new entries and cancels working paper orders; position handling follows explicit simulated policy.
9. No live broker order endpoint, credential or paid data dependency is added in this MVP.

## 8. Delivery gates

- **Specified:** this document.
- **Implemented:** only after code and schema land on the branch.
- **Unit tested:** tests pass locally/CI for exact commit.
- **Backtest validated:** real, entitled, point-in-time data and out-of-sample evidence available.
- **Paper-forward validated:** not yet achieved; end-to-end paper feed/order lifecycle and audit evidence are still required.
- **Live eligible:** not in scope and not authorized.

## 9. Immediate implementation sequence

A. Add explicit index derivative contract/option snapshot models and validation.  
B. Add regime-aware hybrid candidate ranking with abstain and evidence trace.  
C. Add option-spread proposal construction integrated with existing payoff, cost and risk engines.  
D. Add index derivatives backtest fixtures with realistic bid/ask/expiry mechanics and leakage tests.  
E. Add API/paper integration tests for proposal hash, YES/NO, Risk Guardian veto, stale data and kill switch.  
F. Run full CI and record exact commit/test evidence before claiming implementation.
