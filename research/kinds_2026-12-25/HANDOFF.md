# Unfinished work, 25 Dec 2026, 02:20 IST. Not deployed; the live app runs the earlier version.
Done in code: 13 kinds of trade with switches (train.KINDS), deal.py (trade builder, night hedge at 15:00), shield.py (18 risk items, from the Super Hub), regime rule in train.PLAN, loss cap per trade (default Rs 2,000, the owner's words), web/control.js panels, >50% win rule for all agents.
Left: run the whole test suite (tests/test_cortex.py::test_whole_step_and_view_under_load failed once, not looked into; one run stalled near tests/test_iat.py reconciliation), merge the live branch, push, redeploy by commitSha, check /health, then registry + log + Drive note.
Results: cap 2,000 gives 0 tested trades in 2.5 years; 5,000: 21 trades, 81% wins, +36,206; 10,000: 244 trades, 64%, +1,95,301, drawdown 58,669. Iron Condor did not hold (PF 1.11). No CALL buying or future buying passed.
Owner's compression idea (long rest, then an upward break with volume, trailing stop): hourly 300 candles +0.12R, n468, gain in all three years, 36% wins; without compression -0.17R. box.py measures size and time without a candle limit; not finished running.
The >50% rule stops 30 of 31 agents. The 95 measuring tools are shown on screen but mostly do not feed the agents' entries: next job.

02:28 IST: he decides on his own trades. A failed risk assessment is a warning with a yes/no question (take(sure=True)), not a block. Rs 2,000 planned loss stays a hard limit. Agents acting on their own still never take such trades.
