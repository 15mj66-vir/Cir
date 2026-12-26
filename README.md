# Money Making
Hindi mobile web app for NIFTY and SENSEX options. Same-day strategies (intraday.py) are checked on every closed 5-minute candle and closed by 15:15; swing option strategies are held 7 days at most. Modes: paper (automatic), manual (owner trades in Dhan), live (Dhan API). Without Dhan data, paper trades use Black-Scholes prices at India VIX and are marked as estimates.

Risk: 0.5% of total capital per trade sets the quantity, 1.5% a day stops new entries. No trade below 1:2 average risk-reward. Stops trail with the index demand zone (CALL) or supply zone (PUT). Live entries ask the owner each time unless he types AUTO after 10 closed paper trades.

Stock rules (swing / positional, weeks long) and the longer option strategies run again (22 Dec 2026); only the short-swing option set keeps the 7-day limit. Live prices for NSE, BSE and MCX come from the Dhan WebSocket feed (livefeed.py, read-only). advisor.py names the best strategy of the day from tested risk-reward and expectancy, with ATM Greeks, and speaks it. Minimum risk-reward is 1:2 by default (setting: 1:1.5), with no upper limit.

Parts around the engine: `scanner.py` (F&O shares, tested breakouts), `every.py` (all NSE/BSE shares, lifetime high and low), `ta.py` (technical analysis), `options.py` (option desk), `world.py` (world markets, India opening forecast, news), `hub.py` (timing, repair, backup, Paper test book). `champions.py` (Luk and Adhikary setups: EMA order, anchored VWAP, pullback, VCP, sector and market strength, call or call spread; Paper test book only). None of these can place a real order; only `engine.py` can, and only in Live mode switched on by the owner.

Event guard (23 Dec 2026): `world.py` blocks a new share purchase when that company's result is due today or next session, or for 20 sessions after a USFDA observation, warning letter or import alert in its exchange filings. Exits and trailing stops are never affected.

Live screen (23 Dec 2026): `/watch` (watch.py) shows open and closed paper trades, their path, stop and condition, without a login. It needs the key in MM_WATCH (after # in the link), is read-only and never shows live or manual trades or broker data.

VCP and the market rule (23 Dec 2026): `pivot.py` (vcp.py is the strict variant) reads every NSE share after the close (trend template, contractions, volume, pivot, stop) and buys the pivot break with paper money in the test book. No share is bought in the main account, in any mode, unless more than 50% of NSE shares are above their 50-day average (`Pivot.why`, checked in `Engine.guard`). Test on 2,485 shares, 2010-2026, is in pivot_test.json.

Real-money safety (23 Dec 2026): every live single-leg position also gets a stop-loss order at the exchange, a little under the app's stop (`Engine.protect`); the app cancels it before it sells. Orders can leave through a fixed-IP proxy (`MM_DHAN_PROXY`). A hung engine ends the process after 15 minutes in market hours so the host restarts it. NSE's holiday list is loaded twice a day.

`five.py`: owner's order of 23 Dec 2026. Five VCP shares go into the main Paper account free of every gate (kill switch and the 0.5% loss limit stay). VCP trades are not cut at once: at most 1% of the money in the share is lost (or less, when the last contraction is nearer), buying price after a gain of one risk, then each daily swing low; out when the price closes under the 20-day average.

Hedging department (26 Dec 2026): `hedge.py`, `hmarket.py`, `hdesk.py`, `hedge_ev.json`, `web/hedge.js` and `tests/test_hedge.py` are the same files as in the Intelligent AI Trading branch, where they are described; `hlink.py` joins them to this app. It trades in a Paper account of its own.

Correlation page (26 Dec 2026): Agents, tab "मेल और हेज". It reads the two tools `match` and `calm` of the Intelligent AI Trading app over the same read-only feed, and has the owner's own-number simulator. Information only; it does not change a trade.

Portfolio department (26 Dec 2026): `folio.py` with `pfmath.py` (same file as in the Intelligent AI Trading branch). All open trades as one book: share of the risk, minimum-variance split, added-up Greeks, index hedge in whole lots (shown, not placed) and the Portfolio Guardian in `Engine.guard`, which refuses a new trade that lifts the loss of a one-in-twenty day above 1.5% of capital. Trades marked free (`five.py`) are not gated but do count in the book. Screen: scanner, tab Portfolio.

Shared days (26 Dec 2026, from the owner's screenshot of ChatGPT's calendar validator): `dates.py`, the same file as in the Intelligent AI Trading branch. Two price series are compared only over days on which both have their own real price. Used by the hedging department and the Portfolio department. `Engine.guard` also asks the hedging department (`hdesk.veto`) before every index option trade.
