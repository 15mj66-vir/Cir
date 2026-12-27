# एनालिसिस विभाग, 28 Dec 2026
Source: the owner's ChatGPT lesson "एडवांस एनालिसिस मास्टरक्लास": 30 departments, 619 topics. One tool each (analt1-3.py), one agent a department, one chief (analysis.py).

`bt.py` / `sum.py`: 40 liquid NSE shares and NIFTY, Yahoo daily candles, ten years, every tenth session, only what stood on the chart that evening. Departments 7, 8 and 21-27, 29 need data that nobody gives away for the past (order book, option chains, news), so they were not tested.

Result: no department's word was worth more than luck over the next 5 or 10 sessions. Of the tools that spoke often enough, 8 were past |t| = 2, and luck alone gives about 10. The chief's side traded with its own stop and 1:2: about -0.05 of the risk a trade after 0.26% cost; with all five chart conditions about zero (477 trades).
Therefore the department explains and plans, and neither opens nor stops a trade. It writes its opinions down and judges them five sessions later; if that record becomes good, the owner can decide again.
The shares are today's large ones (survivorship). The average move is taken off, which removes most but not all of that.
