# Money Making

Hindi mobile web app: scans Nifty 50 after each close, proposes tested trades, waits for the owner's YES, then manages stop, trailing and exit by fixed rules. Modes: paper, manual (owner trades in Dhan), live (Dhan API).

Run: `MM_SETUP=<24+ random chars> MM_DATA=./data uvicorn app:app` then open `/#setup=<same chars>` once to set the password. Tests: `pytest -q tests` (fake Dhan server). One worker only: the engine is a single background thread.

Environment: `MM_DATA` (persistent folder), `MM_SETUP` (one-time setup key), `MM_SECRET` (Fernet key that encrypts the Dhan token). No secrets belong in this repository.

Risk-reward: no trade below 1:2 (average tested win / average loss, after this order's charges). All stock rules share one exit: 3 ATR stop, 4.5 ATR trailing, max 120 sessions.

Risk: 0.5% of total capital per trade sets the quantity. Stops trail live: 4.5 ATR behind the best price, or the newest hourly higher low (lower high for PUTs) when nearer. Live entries ask the owner each time unless he types AUTO after 10 closed paper trades.
