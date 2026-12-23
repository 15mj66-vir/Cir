# Intelligent AI Trading
Autonomous **paper** trading for NSE shares and MCX commodities, with an option lab. Hindi installable web app for desktop, laptop, Android, iPhone and iPad. It contains no code that can reach a broker.

Built from the owner's 161-page specification (23 Dec 2026). Flow: `data.py` (NSE daily files, quotes) > `rank.py` (signals, ML score) > `agents.py` (committee) > `risk.py` (Risk Guardian, 15 checks, veto) > `broker.py` (paper orders: ACK, partial fills, charges) > `engine.py` (monitoring, stops, exits, reconciliation, learning) > `app.py`, `web/`.

Rules: 0.5% of capital per trade, 1% open risk, 1% a day, 2.5% a week, warning at 3% drawdown, review at 5%. Shares are bought only when more than half of the traded shares are above their 50-day average and the ML score is in the top 5% of recent signals. Stops sit beyond the last swing (1.2 to 3 ATR), trail by ATR and never move back.

`model.json` holds the model and its walk-forward test: 2,295 NSE shares (364 since delisted), 2013-2026, trained each year on earlier years only. `quant.py` is shared by the test and the app. Tests: `python -m pytest tests`.

Environment: `IAT_DATA` (volume), `IAT_SETUP` (one-time key for creating the password).
