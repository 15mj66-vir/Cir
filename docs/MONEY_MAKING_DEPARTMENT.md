# Department 21 — Money Making Intelligence

**Status (21 Dec 2026):** code, tests and a full real-data backtest are in this branch. Paper and advisory only; nothing here places an order. Registry tool T-644 (strategy composite score) is implemented in `scoring.py`.

## What it does

```text
Market data (daily OHLCV, delivery) -> regime (5 trend x 3 volatility states)
  -> strategy library (16 rules, 14 strategy departments)
  -> validation (in-sample / out-of-sample, walk-forward selection, Monte Carlo,
     random-entry check, 3x slippage stress, parameter sensitivity)
  -> T-644 score + selection gate (in-sample only)
  -> regime filter -> Risk Guardian -> advisory proposal -> existing risk gate -> your Yes/No
```

| File | Role |
| --- | --- |
| `money_making/features.py` | Loads eod2 CSV, cuts corporate-action jumps, precomputes indicators (no look-ahead) |
| `money_making/regimes.py` | Market trend (strong bull … strong bear) and volatility state |
| `money_making/library.py` | 16 strategy rules; untestable departments listed in `NOT_TESTABLE` |
| `money_making/engine.py` | Single-trade walker, standalone test, Rs 20 lakh portfolio under the Risk Guardian |
| `money_making/validation.py` | Trade and equity metrics, Monte Carlo, random-entry benchmark, regime split |
| `money_making/scoring.py` | T-644 score and the selection gate |
| `money_making/selector.py` | Which strategies may trade, in which regimes (past trades only) |
| `money_making/department.py` | Today's regime, active strategies and proposals |
| `scripts/money_making_backtest.py` | Full daily validation; writes `docs/evidence/money_making_backtest.json` |
| `scripts/money_making_intraday.py` | Nifty 15-minute ORB test; writes `docs/evidence/money_making_intraday.json` |

## Risk Guardian (standing rules)

- 0.5% planned risk per trade (Rs 10,000 on Rs 20 lakh), costs inside the ceiling (`risk.evaluate_risk`).
- ATR stop and ATR trailing stop; no fixed-percent stop or target.
- Daily loss limit 1.5%: no new entries that day.
- At most 10 positions, 5% total open planned risk, 20% of capital notional per position, 2x gross notional.
- One position per stock. Shorts are stock futures.

## Data and costs

- Stocks: the 50 current Nifty 50 constituents, NSE daily bhavcopy data from `github.com/BennyThadikaran/eod2_data` (split and bonus adjusted), to 18 Dec 2026. Three unadjusted jumps (ADANIENT 2015, BHARTIARTL 2009, TMPV 2025 demerger) are cut into separate pieces.
- Market regime proxy: NIFTYBEES. Intraday: Nifty 1-minute bars, `github.com/technovusin/nifty50-historical-data`.
- Costs: 2026 stock-futures rates (STT 0.05% sell, stamp 0.002% buy, NSE + SEBI, GST 18%, Rs 20 an order) plus 0.05% slippage a side (assumed). Stress test at 0.15%.
- **Survivorship bias:** today's Nifty 50 list is used for all years, which flatters long strategies. Results are an upper bound until point-in-time constituents are used.

## Results (out-of-sample 2019-01-01 to 2026-12-18, Rs 20 lakh paper account)

| Run | Final equity | CAGR | Max drawdown | Sharpe | Trades | Profit factor | Expectancy |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| B. Walk-forward, strategies re-selected each January from past data only | Rs 32.82 lakh | 6.4% | 15.5% | 0.87 | 778 | 1.38 | +0.17R |
| A. Fixed selection from 2010–2018 | Rs 35.56 lakh | 7.5% | 11.1% | 1.01 | 845 | 1.45 | +0.18R |
| C. All 16 strategies, no gate or regime filter | Rs 25.61 lakh | 3.2% | 23.1% | 0.41 | 1,147 | 1.12 | +0.05R |
| Nifty buy and hold (NIFTYBEES) | Rs 51.78 lakh | 12.7% | 36.3% | 0.87 | — | — | — |

Run B is the honest number: it never uses a result it could not have known. The gate and regime filter more than double the return of the unfiltered library (C) and cut its drawdown. The department does **not** beat buying the index in this rising period; it earns about half the index return with well under half the drawdown.

Per-strategy results, regime splits, Monte Carlo, random-entry checks and the 2026 selection are in the JSON evidence. Key findings:

- Passed the gate in 2010–2018 and stayed positive after 2019: `trend_ema_cross` (+0.33R, t 4.8), `pullback_ema20` (+0.14R, t 4.4), `momentum_rsi`, `nr7_breakout`.
- Rejected and negative out-of-sample: `breakdown_55`, `momentum_short` (both shorts), `meanrev_rsi2`, `range_bollinger`, `squeeze_breakout`.
- Many long rules did not beat random entry days with the same exits: their profit comes mainly from being long Nifty 50 stocks with trailing stops, not from the entry signal. `trend_ema_cross` and `choch_reversal` beat random entries in all 20 runs.
- Intraday 15-minute ORB on Nifty: −0.11R a trade out-of-sample (t −3.8) after costs; rejected.
- Options, volatility and arbitrage departments are not tested: no historical option premiums, IV or basis data here.

## Next steps

1. Point-in-time Nifty 50 / Nifty 500 constituents to remove survivorship bias.
2. Historical option chain data to test the options departments.
3. Paper trading of run B's selection before any further step.
