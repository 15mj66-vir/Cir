# Central Super Brain

`akhand_arth.super_brain.run_hub` runs all 21 departments once, in a fixed order, and returns one
decision: `NO_TRADE` with every reason, or a paper proposal that still needs the owner's approval.

```
data + safety -> research -> strategy -> backtest -> probability -> risk -> allocation -> proposal
```

- HTTP: `POST /v1/hub/run`, `GET /v1/hub/departments` (bearer token). The server's capital, costs and
  kill switch override the caller's.
- Command line: `akhand-arth hub --bars bars.csv --costs config/costs.example.json --instrument NIFTY
  --licensed`

## Rules

- Nothing is fetched and no broker is called. Input that is missing gives `no_data`, never a guess.
- Any department that is blocked or broken stops the trade.
- A strategy may propose only if, on the supplied history, it has at least 40 trades, 0.05R average,
  profit factor 1.10 and t of 2, and still passes after correction for every strategy tried. This is
  one history, so a pass is weaker than the two-period test used for the Money Making strategies.
- Planned loss stays within 0.5% of capital, costs included. A gap can still lose more.
- If the run cannot be written to the audit log, there is no trade.

## Result on real Nifty data, May 2021 to July 2026

`scripts/super_brain_real_data.py`, evidence in `docs/evidence/super_brain.json`.

| Bars | Runs | With a signal | Proven strategy | Trades proposed | Departments that failed |
|---|---:|---:|---:|---:|---:|
| Daily | 172 | 15 | 0 | 0 | 0 |
| 15 minute | 248 | 27 | 0 | 0 | 0 |

- The hub works; its three library strategies have no proven edge, so it stays out.
- A cycle or the learning model passed its own test in 2% to 5% of runs. That is about what luck gives.
- Costs were the example schedule, and index bars have no volume, so two of the three strategies could
  not signal.

## Still needed from outside the code

| Need | For |
|---|---|
| Dhan token and Data API subscription | live prices, futures, option chain |
| Depth and trade feed | Order Flow |
| Company accounts, and a licensed news source | Fundamental Analysis, News & Event |
| A hosted server for this API | connecting this engine to the Floot app |
| A strategy that passes, broker approval and a static IP | any discussion of real orders |

The 500 roles in `config/agent_registry.json` are descriptions. They are not 500 running agents.
