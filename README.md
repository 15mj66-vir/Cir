# Money Making

Hindi mobile web app: scans Nifty 50 after each close, proposes tested trades, waits for the owner's YES, then manages stop, trailing and exit by fixed rules. Modes: paper, manual (owner trades in Dhan), live (Dhan API).

Run: `MM_SETUP=<24+ random chars> MM_DATA=./data uvicorn app:app` then open `/#setup=<same chars>` once to set the password. Tests: `pytest -q tests` (fake Dhan server). One worker only: the engine is a single background thread.

Environment: `MM_DATA` (persistent folder), `MM_SETUP` (one-time setup key), `MM_SECRET` (Fernet key that encrypts the Dhan token). No secrets belong in this repository.
