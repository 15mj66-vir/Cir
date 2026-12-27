# The whole app as one trader

Order: the owner's, 27 Dec 2026: run the app and its agents over the past, see whether it is the best analyser, teach it to trade from its own analysis.

`dl.py`, `panel.py`, `mkt.py` of research/room_2026-12-27, then `run.py`, `e2e.py`, `pf.py`, `pf2.py` here. Every NSE share 2016-26 (dead ones too), signals 2018-26. Chart room, market, regime, 1:2 rule; not in it: larger timeframes (htf), environment, order book, options, news. Next-open entries, the app's stops, exits and costs. Rs 20 lakh, risk Rs 5,000 a trade, Rs 2 lakh a position, 20 positions, 4 new a day, none after a day of -1.5%. Idle cash earns nothing, NIFTY is without dividends. Ties in random order, mean of five.

Yes: 20,205 signals at +0.17 of the risk; no: +0.04. As an account: yes +4.9% a year, every signal +2.0%, no -0.8%, NIFTY +10.3%; deepest fall 24, 34, 35 and 38%. So the reading helps and the account still trails the index. The room's weights were fitted on 2018-22; on 2023-26 alone: yes +4.1%, NIFTY +8.7%.

Teaching: two learners (trees, ridge) saw 240 readings of each signal, learned only from trades closed before each year and chose in that year. Correlation with the result by year -0.06 to +0.10, both signs. Agents and learner together +5.5 and +2.6% against +7.0% for the agents alone (2020-26). Not used.
Taking the agents' yes in order of the room's own score looked better as an account (+6.7%), but within a day the better half made no more than the worse half (-0.07, 90% -0.17 to +0.04), so it is not evidence and not used. Only buying while more than half of all shares are over their 50-day mean helped in 2023-26 and hurt in 2018-22: not used.
