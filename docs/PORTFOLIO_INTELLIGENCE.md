# Portfolio Intelligence subsystem

Six engines under one Risk Guardian. Research and paper only; there is no order route.
Code: `src/akhand_arth/portfolio_intel/`. Install: `pip install -e ".[quant]"`.

| Engine | Module | Checked against |
|---|---|---|
| Data and session alignment | `data.py` | Hand-made faults; New York close never used on the same date |
| Correlation, beta, DCC-GARCH, tail dependence, breakdown alert | `correlation.py` | Known synthetic correlation, direct numpy calculation |
| Ledoit-Wolf, minimum variance, risk parity, max diversification, ES budget | `allocation.py` | scikit-learn, textbook two-asset answer |
| Rupee Greeks, full revaluation, stress grid | `greeks.py` | Bumped revaluation |
| Hedge bands, futures lots, ranking of futures / options / reduction | `hedge.py` | The specification's worked example |
| VaR, ES, drawdown, block bootstrap | `risk_measures.py` | Hand calculation |
| Order-book fills, YES/NO desk, reconciliation | `fills.py`, `desk.py` | Unit tests |
| Risk Guardian | `guardian.py` | Stale feed, kill switch, naked selling tests |

## Differences from the ChatGPT specification
- The 1% "exceptional" risk mode is left out. The owner's rule is 0.5% maximum; the code refuses more.
- 1.5% is the daily loss stop.
- Gold in the backtest is GOLDBEES (NSE hours), not MCX futures. MCX history needs a licence.

## Results on real data (evidence: `evidence/portfolio_intelligence_2026-12-26.json`)
Correlation and allocation: 5 Jan 2010 to 18 Dec 2026. Options: Jan 2016 to Nov 2026, NSE closing premiums.

- A 20-day correlation is a poor forecast of the next 20 days (mean error 0.26). 250-day (0.200) and
  DCC-GARCH (0.199) are the best and equal, so use 250-day.
- After a breakdown alert the pair went back towards its old value in 67 of 102 cases. Alerts mean review, not exit.
- Allocation, walk-forward from Jan 2014: maximum drawdown 38% (Nifty), 21% (equal weight), 11% (risk parity),
  8% (minimum variance). Returns fall too: 12.2%, 11.5%, 8.5%, 7.2% a year.
- Short monthly strangles, 3 lots each of Nifty and Bank Nifty at today's size, after costs: unhedged lost
  Rs 40.5 lakh; with a daily futures hedge made Rs 18.2 lakh; the same hedge done one day late made Rs 2.5 lakh.
- No unhedged or 5-delta-wing structure passes the 0.5% limit. The narrow one-lot condors that pass lost money
  after costs over the test.

## Known limits
- Daily closes only: hedges are assumed to trade at the close that triggered them.
- Contract size is today's, scaled to each cycle's index level. Slippage is assumed, not measured.
- The Nifty/Bank Nifty series exclude dividends; USD/INR excludes the interest gap.
- 30 Mar 2021 is missing from the public NSE archive. Bank Nifty has 122 cycles, Nifty 128.
- Not connected yet: live Dhan feed and option chain, MCX, intraday history.

Reproduce: run the four scripts in `scripts/portfolio_intel/` from an empty folder, `fetch_*` first.
Raw exchange data is not stored here; redistribution needs a licence.
