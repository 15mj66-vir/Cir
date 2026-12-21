# GM-ISB-001 executable strategy and validation contract

## Identity
- ID: GM-ISB-001
- Version: 1.0.0 (initial executable research implementation)
- Styles: intraday, swing, positional. Run each style against its own execution-timeframe dataset.
- Capital default: INR 2,000,000.
- Planned risk ceiling: 0.5% per trade, including estimated costs, enforced by the existing deterministic risk engine.
- Exit: trend-following ATR trail, default 3 × ATR(14); no fixed profit target.

## Implementation
`akhand_arth.gm_isb.gm_isb_strategy` builds a repository-native Strategy object and runs through the existing event-driven `run_backtest`. It:
1. Uses completed execution bars only.
2. Confirms 20/50 EMA direction on the execution timeframe.
3. Optionally aligns named higher timeframes using only bars whose close timestamp is at or before the signal timestamp.
4. Detects a 20-bar breakout, 1.5x prior-20-bar volume expansion, and a retest/confirmation within the configured 1–4 bar window.
5. Applies a deterministic 100-point score (default threshold 80). OHLCV cannot establish institutional identity, and the liquidity score is only a volume-history proxy.
6. Derives a structural/ATR stop distance. Existing risk sizing includes the supplied cost schedule.
7. Exits using the existing event-driven backtest's trailing stop, set to 3 × ATR(14). Intraday profile additionally flattens at 15:25 Asia/Kolkata and at an observed session boundary.

## Running
Install the project and development dependencies, then run:
```bash
python -m akhand_arth.gm_isb \
  --bars data/nifty_5m.csv \
  --confirm-bars daily=data/nifty_daily.csv \
  --confirm-bars weekly=data/nifty_weekly.csv \
  --required-confirmations daily weekly \
  --costs config/costs.example.json \
  --capital 2000000 --style intraday
```

Run separate datasets/configurations for swing and positional styles. CSV columns must be `time,open,high,low,close,volume`; timestamps must be ISO-8601 with timezone offsets and strictly increasing; timestamps must represent candle close times for no-lookahead timeframe alignment. Cost JSON is explicitly an example: replace with dated, verified broker charges before interpreting results.

## Known limitations / non-claims
- The module does not fetch market data, connect to Dhan, submit orders, or enable live trading.
- It does not yet synthesize monthly/weekly/daily/4h/1h/15m/5m bars from tick data; callers must supply clean, aligned timeframe CSVs.
- Volume is not proof of institutional participation; OHLCV lacks order-book identity and participant classification.
- The current engine's gap fills can exceed the planned 0.5% risk ceiling. The 0.5% is a sizing target, not a guaranteed maximum realized loss.
- No profitability claim is made. No performance numbers are valid until representative licensed data, realistic charges/slippage, walk-forward and out-of-sample tests are run.
- This first version is a research/paper module; no live execution integration.

## Validation required before paper promotion
Unit tests, full repository CI, multiple instruments, market regimes, costs stress, walk-forward, out-of-sample, and paper-forward test. Report expectancy, profit factor, drawdown, trade count, holding period, false-breakout rate and execution slippage separately for intraday, swing and positional profiles.
