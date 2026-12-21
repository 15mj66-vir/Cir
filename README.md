# Money Making
Hindi mobile web app for NIFTY and SENSEX options. Same-day strategies (intraday.py) are checked on every closed 5-minute candle and closed by 15:15; swing option strategies are held 7 days at most. Modes: paper (automatic), manual (owner trades in Dhan), live (Dhan API). Without Dhan data, paper trades use Black-Scholes prices at India VIX and are marked as estimates.

Risk: 0.5% of total capital per trade sets the quantity, 1.5% a day stops new entries. No trade below 1:2 average risk-reward. Stops trail with the index demand zone (CALL) or supply zone (PUT). Live entries ask the owner each time unless he types AUTO after 10 closed paper trades.

Stock rules in strategies.py are retired (they held for weeks); they stay only so that old records can be read.
