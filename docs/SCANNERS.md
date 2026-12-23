# Scanners: record highs and graded trades (Department 21)

**Status (23 Dec 2026):** built and tested on real data. Advisory and paper only. **No entry here is proven to beat buying on random days in a full account**, so nothing is approved for real money.

## Use

```
akhand-arth scan --data EOD2_DAILY_DIR --costs config/costs.stock-futures.json --out data/scan.json
```

About 20 seconds. The Super Hub API serves the saved file at `GET /v1/scanner/latest`; check `as_of`. Data: `github.com/BennyThadikaran/eod2_data`, folder `daily/`; update it before each scan.

| Part | File |
| --- | --- |
| Record-high odds within 5 trading days, sectors and stocks | `money_making/ath_scanner.py` |
| Ten checks, grade A to D, hit rate of 1:2 to 1:10 | `money_making/trade_scanner.py` |
| Load, learn, daily report | `money_making/scanner_run.py` |
| Sector of each stock (hand-written, not NSE's official list) | `config/sector_map.json` |
| Validation | `scripts/scanner_backtest.py` -> `docs/evidence/scanner_backtest.json` |

The ten checks: market trend, sector strength, own trend, momentum, 6-month strength against Nifty, delivery buying, demand volume, nearness to support, supply above, quiet volatility. Not available, and reported as missing: FII/DII flows, order-book liquidity, option chain and open interest, news and results.

## Results (learned on data to 2018, judged from 2019)

**Can a record high be seen a week ahead?** Partly.

| | Sectors | Stocks |
| --- | ---: | ---: |
| New high within a week after an early alert (odds 50% or more, no new high for 20 days) | 64% | 67% |
| New high within a week on any day | 14% | 8% |
| Share of fresh highs that had odds of 50% or more a week before | 16% | 8% |
| Average return in the week after an early alert | +0.36% | +0.30% |
| Average return in any week | +0.31% | +0.42% |

The odds are well calibrated, but almost all of the information is the distance to the high, and an alert did not lead to a better week. None of the 12 record-high entry and exit pairs beat random entry days.

**Does scrutiny pick better trades?** No. Grade A reached 1:2 on 30% of days, 1:3 on 22%, 1:5 on 18% and 1:10 on 10%, against 28%, 21%, 15% and 8% for every day. After costs, and compared within the same month, grade A earned less than the average stock.

**Rs 20 lakh paper account from 2019**

| Entry | CAGR | Max drawdown | Random days, mean CAGR |
| --- | ---: | ---: | ---: |
| Grade A, 1:2 | 1.5% | 32.1% | 4.6% |
| Grade A, 1:3 | 3.3% | 27.2% | 7.4% |
| Grade A, 1:5 | 8.2% | 21.3% | 9.0% |
| Grade A, 1:10 | 8.2% | 23.8% | 11.0% |
| `trend_ema_cross`, 1:10 | 5.6% | 14.5% | 6.4% |
| Nifty buy and hold (NIFTYBEES) | 12.5% | 36.3% | |

**Which entry produces trades?** 16 library rules were tried at five exits each. Four passed the 2010-2018 gate; only `trend_ema_cross` at 1:10 (3 ATR stop, at most 120 days) then beat random entries per trade (+0.47R against +0.34R, 20 of 20 runs). One survivor in 80 can be luck, and it did not beat random days as an account. It wins 37% of trades; the 1:10 target itself is hit about 2% of the time, so most trades end at the stop or the time limit.

## Limits

- Stocks are today's large companies. Failed companies are missing from the data, which flatters every long result and especially weak stocks that later recovered.
- Index files start in February 2012 and use closing prices; an earlier peak (Nifty Realty in 2008) is not seen.
- The Sensex itself is not in the data; HDFC's Sensex ETF stands in for it.
- Quantities are in shares. A futures lot can be larger and break the 0.5% risk ceiling.
- Long side only: both short rules lost money.
