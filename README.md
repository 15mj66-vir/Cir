# Intelligent AI Trading
Autonomous **paper** trading for NSE shares and MCX commodities, with an option lab. Hindi installable web app for desktop, laptop, Android, iPhone and iPad. It contains no code that can reach a broker.

Built from the owner's 161-page specification (23 Dec 2026). Flow: `data.py` (NSE daily files, quotes) > `rank.py` (signals, ML score) > `agents.py` (committee) > `risk.py` (Risk Guardian, 15 checks, veto) > `broker.py` (paper orders: ACK, partial fills, charges) > `engine.py` (monitoring, stops, exits, reconciliation, learning) > `app.py`, `web/`.

Rules (owner, 24 Dec 2026): at most Rs 1,000 planned loss per share with charges, stop never more than 5% away, Rs 5,000 open risk, new entries stop at Rs 5,000 loss a day or Rs 30,000 a week, warning at 2% drawdown, review at 3%, Rs 1 lakh per share. Shares are bought only when more than half of the traded shares are above their 50-day average and the ML score is in the top 5% of recent signals. Stops sit beyond the last swing (1.2 to 3 ATR, capped at 5%), trail by ATR and never move back.

`model.json` holds the model and its walk-forward test: 2,295 NSE shares (364 since delisted), 2013-2026, trained each year on earlier years only. `quant.py` is shared by the test and the app. Tests: `python -m pytest tests`.

Environment: `IAT_DATA` (volume), `IAT_SETUP` (one-time key for creating the password).

## Options (`opt.py`, `intraday.py`)
NIFTY only, always hedged. Auto trade (paper): expiry-day pullback debit spread (ATM bought, 200 points further sold), at least 50 points of room, exit at a 780 rupee loss, zone break or 15:14. All Greeks, chain, strategies with payoff on the options screen. Results in `model.json` come from replaying this same code over real 1-minute prices, Nov 2021 to Nov 2026.
Agents (24 Dec 2026): `arena.py` gives every trading agent its own Rs 20 lakh paper account with full authority over it (0.5% risk a trade, 1.5% a day, stops never fall): twelve share strategies, ML choice, commodities, OI, index and F&O debit spreads, the live hunter (every liquid NSE/BSE share each 30 seconds), the A2A team (specialists answer a task, risk and news may veto) and the chief, which follows the best records. `desk.py`: 20 departments, 49 specialists on real data. `library.py`: 18,900 agents and MCP servers from Hugging Face, AgentVerse-5K (MIT, bundled index), CrewAI, AgentGid and the MCP Registry; a search list only, nothing external is run. The main account is untouched. `IAT_FEED`: comma-separated read-only keys for the owner's other two apps (`/api/agents/*`, header `x-feed`).
