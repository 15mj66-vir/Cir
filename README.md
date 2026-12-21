# Money Making

Hindi mobile web app: scans Nifty 50 after each close, proposes tested trades, waits for the owner's YES, then manages stop, trailing and exit by fixed rules. Modes: paper, manual (owner trades in Dhan), live (Dhan API).

Run: `MM_SETUP=<24+ random chars> MM_DATA=./data uvicorn app:app` then open `/#setup=<same chars>` once to set the password. Tests: `pytest -q tests` (fake Dhan server). One worker only: the engine is a single background thread.

Environment: `MM_DATA` (persistent folder), `MM_SETUP` (one-time setup key), `MM_SECRET` (Fernet key that encrypts the Dhan token). No secrets belong in this repository.

Risk-reward: no trade below 1:2 (average tested win / average loss, after this order's charges).

Risk: 0.5% of total capital per trade sets the quantity. The stop sits just under the recent demand zone (daily swing low confirmed by 5 sessions, minus 0.25 ATR, at least 1 ATR from entry) and moves up with each newer zone, checked live on hourly bars. PUT/CALL trades also leave when the index breaks its recent supply/demand zone. Live entries ask the owner each time unless he types AUTO after 10 closed paper trades.
