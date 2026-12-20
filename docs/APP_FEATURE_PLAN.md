# ऐप की पूरी फ़ीचर सूची (उपयोगकर्ता की माँग के अनुसार)

यह सूची उपयोगकर्ता की हर माँग को एक जगह रखती है, ताकि कुछ छूटे नहीं।
किसी दूसरे ऐप (AlgoTest, TradingView, Tickertape, IPO ऐप) का नाम, डिज़ाइन या
कोड कॉपी नहीं किया जाएगा; केवल उसी तरह की सुविधाएँ अपने डिज़ाइन में बनेंगी।

स्थिति: ⬜ बाकी · 🟨 चल रहा · ✅ पूरा (tests सहित)

## 0. नींव (Foundation)
- ✅ ChatGPT के 55 खुले PR का काम एक branch पर जोड़ना, सभी tests हरे
- ⬜ एक ही application, दोहराए गए हिस्से हटाना
- ⬜ Backend API को host करना और डैशबोर्ड से जोड़ना

## 1. एल्गो प्लेटफ़ॉर्म (AlgoTest जैसी सुविधाएँ)
- ⬜ Options backtest: strike चुनना (ATM/ITM/OTM, premium के हिसाब से), SL, target,
  trailing SL, re-entry, entry/exit समय, तय समय पर square-off
- ⬜ Strategy builder (बिना कोड) + payoff graph + Greeks
- ⬜ Forward test और paper trading
- ⬜ Simulator: पुराने दिन को दोबारा चलाकर अभ्यास
- ⬜ Signals / webhook (TradingView-style alert से entry प्रस्ताव)
- ⬜ Portfolio, P&L रिपोर्ट, trade journal

## 2. Strategies (हर strategy backtest और paper test के बाद ही "validated")
- 🟨 Trend Pullback, Liquidity Sweep, Breakout + Retest (पहले से मौजूद)
- ⬜ Option selling: short straddle, short strangle, iron condor, iron butterfly,
  bull put / bear call credit spread
- ⬜ Hedging: protective put, collar, covered call, hedged straddle/strangle
- ⬜ हर strategy का backtest और walk-forward रिपोर्ट; कोई "गारंटीड मुनाफ़ा" दावा नहीं

## 3. Charts (TradingView जैसी सुविधाएँ)
- ⬜ Candle chart, कई timeframe, indicators, drawing tools
- ⬜ Watchlist, price/indicator alerts
- ⬜ अपना indicator / नियम लिखने की सुविधा

## 4. Screener और Scanner (Tickertape / NSE-BSE scanner जैसी सुविधाएँ)
- ⬜ Fundamental screener: P/E, ROE, debt, growth, sector तुलना, stock scorecard
- ⬜ Technical scanner: top gainers/losers, 52-week high/low, volume shockers,
  breakout, RSI/MACD crossover
- ⬜ F&O scanner: OI buildup (long buildup, short covering, short buildup, long unwinding),
  PCR, max pain
- ⬜ Delivery %, bulk/block deals
- ⬜ Portfolio विश्लेषण

## 4b. Options analytics (Sensibull जैसी सुविधाएँ)
- ⬜ Option chain: OI, OI बदलाव, IV, Greeks
- ⬜ बाज़ार के अनुमान (तेज़ी/मंदी/साइडवेज़) के हिसाब से तैयार strategies
- ⬜ Virtual (paper) trading
- ⬜ IV chart, IV percentile/rank, PCR, max pain
- ⬜ FII/DII data, events कैलेंडर (results, expiry, नीतिगत घोषणाएँ)

## 5. IPO
- ⬜ आने वाले / खुले / सूचीबद्ध IPO, subscription स्थिति, allotment स्थिति
- ⬜ Listing gain/loss
- ⬜ GMP: अनौपचारिक बाज़ार अनुमान के रूप में साफ़ लेबल के साथ

## 6. ट्रेडिंग के लिए तैयार (Ready-to-trade)
- 🟨 Risk engine: प्रति trade ≤ 0.5% (लागत सहित), daily/portfolio limits, kill switch
- 🟨 हर entry पर मानव Yes/No मंज़ूरी, audit trail, reconciliation
- ⬜ Dhan live order adapter: उपयोगकर्ता की अपनी key (server-side secret),
  हर trade पर Yes/No, kill switch; उपयोगकर्ता के स्पष्ट रूप से चालू करने तक बंद
- ⬜ Live data (Dhan) — उपयोगकर्ता की key और data entitlement चाहिए

## 7. AI / एजेंट
- 🟨 500-role catalogue, least-privilege permissions, 20 departments
- ⬜ Research एजेंट (OpenAI/DeepSeek/Perplexity) — केवल सलाह, अंतिम फ़ैसला risk engine
  और उपयोगकर्ता का

## ज़रूरी डेटा स्रोत (उपयोगकर्ता से चाहिए)
| सुविधा | स्रोत |
|---|---|
| Live quotes, option chain, orders | Dhan API (उपयोगकर्ता की key) |
| Fundamentals, IPO, bulk deals | लाइसेंस वाला data provider या सार्वजनिक exchange files |
| पुराना intraday/options data (backtest) | Dhan historical API या खरीदा गया dataset |
