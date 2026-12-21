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
| `money_making/intraday_options.py` | 16 intraday Nifty option strategies: 4 buying, 4 selling, 3 gamma blast, 5 scalping |
| `scripts/intraday_options_backtest.py` | Tests them on real option prices; writes `docs/evidence/intraday_options.json` |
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
- Intraday Nifty options are tested below. Positional options, volatility and arbitrage are not.

## Intraday Nifty options (21 Dec 2026): 0 of 16 strategies passed

Real one-minute option prices, 1,228 days and 256 expiries, 14 Jun 2021 to 2 Jul 2026. A strategy
passes only if it clears the selection gate in 2021-2023 **and** in 2024-2026 and still makes
money with double slippage. Rules were fixed before the first run and were not tuned afterwards.

| Strategy | Trades 2024-26 | Win | Avg R 2021-23 | Avg R 2024-26 | t 2024-26 |
| --- | ---: | ---: | ---: | ---: | ---: |
| `buy_orb_15m` | 581 | 30% | +0.02 | -0.04 | -0.7 |
| `buy_trend_pullback` | 288 | 31% | -0.12 | -0.10 | -1.3 |
| `buy_day_breakout` | 257 | 31% | -0.15 | -0.18 | -2.2 |
| `buy_last_half_hour` | 600 | 35% | -0.00 | -0.12 | -2.9 |
| `scalp_noise_breakout` | 627 | 34% | -0.04 | -0.10 | -2.4 |
| `scalp_vwap_reversion` | 468 | 45% | -0.13 | -0.07 | -2.1 |
| `scalp_liquidity_sweep` | 786 | 38% | -0.13 | -0.04 | -1.0 |
| `scalp_holy_grail` | 121 | 35% | -0.11 | -0.13 | -1.8 |
| `scalp_order_flow` | 1529 | 33% | -0.07 | -0.10 | -3.7 |
| `gamma_range_break` | 107 | 20% | -0.46 | -0.25 | -1.6 |
| `gamma_straddle_expansion` | 43 | 14% | +0.81 | -0.56 | -4.5 |
| `gamma_oi_unwinding` | 29 | 21% | -0.15 | -0.06 | -0.1 |
| `sell_920_straddle` | 593 | 48% | -0.09 | -0.05 | -1.4 |
| `sell_strangle` | 592 | 54% | -0.08 | -0.06 | -1.9 |
| `sell_expiry_condor` | 124 | 50% | -0.04 | +0.13 | +1.0 |
| `sell_trend_credit_spread` | 365 | 52% | +0.00 | -0.02 | -0.4 |

- **Selling:** `sell_expiry_condor` is the only one positive in 2024-26, but it lost in 2021-23 and
  t = 1.0 is within luck. Its worst trade lost 4.1 times the planned risk: the stop is checked on
  minute closes, so a fast move fills beyond it.
- **Gamma blast:** the best variant of 2021-23 (`gamma_straddle_expansion`, only 20 trades) was the
  worst of 2024-26. No variant is proven.
- **Scalping:** all five lost in both periods. `scalp_liquidity_sweep` is roughly break-even before
  costs (+0.02R); costs turn it negative.
- Sixteen strategies were tried, so one or two would look good by chance alone.

Data: huggingface.co/datasets/thetrademarkk/india-index-options-1m, CC BY-NC 4.0 (personal research
only, not for a paid product). Costs: today's rates on every year (STT 0.15% of sell premium);
slippage max(Rs 0.15, 0.3% of premium) a side is assumed. Scalping "order flow" is an option-volume
proxy; there is no bid/ask or tick data. Checks made: put-call parity error is smallest at zero
time lag, 34 trades were recomputed from the raw files without a mismatch, and a deliberately
future-peeking rule earned +0.77R, so the engine can detect an edge.

Sources for the rules: Zarattini, Aziz and Barbon (2024), "Beat the Market"; Gao, Han, Li and Zhou
(2018), "Market intraday momentum"; Raschke and Connors, "Street Smarts". All are adapted.

## Next steps

1. Point-in-time Nifty 50 / Nifty 500 constituents to remove survivorship bias.
2. Forward paper test of `sell_expiry_condor`, the only candidate worth more evidence.
3. Paper trading of run B's selection before any further step.
