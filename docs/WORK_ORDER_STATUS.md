# कार्यादेश की स्थिति — 20 दिसंबर 2026

ChatGPT के "Principal Engineer & Independent Technical Auditor" कार्यादेश की हर मद।
"पूरा" का मतलब: code मौजूद है और टेस्ट पास हैं। मुनाफ़े या live इस्तेमाल का दावा नहीं।

| मद | स्थिति | कहाँ / क्या बाकी |
|---|---|---|
| 1. पूरे repo का ऑडिट, कमियों की सूची | पूरा | `AUDIT_2026-12-19.md` |
| 2. 500 भूमिकाओं की एक रजिस्ट्री | पूरा | `config/agent_registry.json`, `agent_registry.py`; सभी बंद हैं |
| 2. CrewAI जुड़ाव | पूरा | `crewai_adapter.py`; असली AI मॉडल से जाँच बाकी |
| 2. Orchestration, shared memory, cross-review, consensus | पूरा | `orchestration.py` |
| 2. सीमित agents का prototype और benchmark | पूरा | 3 agents, `akhand-arth benchmark` |
| 3. NSE, BSE, F&O, MCX का modular ढाँचा | पूरा | `feeds.py`, `instruments.py`; **असली feed जुड़ा नहीं** |
| 3. Tick, quote, depth के contracts | पूरा | `market_data.py` (ChatGPT), `replay.py` |
| 3. Order-flow, absorption, imbalance, regime | पूरा | `microstructure.py`, `indicators.py` |
| 3. Missing/stale data पकड़ना | पूरा | `data_quality.py`, `feeds.py` |
| 4. Greeks और volatility | पूरा | `options.py` |
| 4. Strategy Builder और Library | पूरा | `builder.py`, `strategies.py`, `config/strategy.example.json` |
| 4. Backtest, walk-forward, paper trading | पूरा | `backtest.py`, `paper.py`; असली डेटा पर बढ़त साबित नहीं हुई |
| 4. Probability, position sizing, लागत | पूरा | `options.py`, `risk.py`, `costs.py` |
| अतिरिक्त: Floot से जुड़ने के लिए HTTP API | पूरा | `api.py`; कहीं host नहीं हुआ, Floot से जुड़ा नहीं |
| 5. हर ट्रेड पर Yes/No, 0.5% सीमा | पूरा | `paper.py`, `risk.py` |
| 5. Automatic stop, kill switch, audit log | पूरा | `paper.py`, `store.py`, `audit.py` |
| 5. API keys सुरक्षित | पूरा | keys सिर्फ़ server environment से; `.gitignore` |
| 6. अलग branch, टेस्ट, Ruff, CI | पूरा | Python 3.11 और 3.13 |
| 7. Pull Request | पूरा | PR #8 (draft) |
| ChatGPT का स्वतंत्र review | **बाकी** | merge से पहले ज़रूरी |

## जिनके लिए आपकी तरफ़ से कुछ चाहिए

| काम | क्या चाहिए |
|---|---|
| असली AI मॉडल से agents चलाना | API key (server में) या laptop पर Ollama |
| Live NSE/BSE/MCX डेटा | Dhan या Angel One की डेटा API और उसकी अनुमति |
| Live trading | ब्रोकर जाँच, SEBI Algo-ID, अलग से स्पष्ट मंज़ूरी |

## Risk register

| जोखिम | असर | अभी का बचाव |
|---|---|---|
| रणनीतियों में बढ़त नहीं | paper में भी नुकसान | चालू न करें; नई रणनीति walk-forward से गुज़रे |
| Gap या slippage | नुकसान 0.5% से ज़्यादा | रोज़ की नुकसान सीमा, kill switch; गारंटी नहीं |
| Futures lot बड़ा | 0.5% में 1 lot नहीं बैठता | रिस्क इंजन ट्रेड मना करता है |
| AI का गलत जवाब | गलत राय | AI के पास order का अधिकार नहीं; code दोबारा गणना करता है |
| डेटा का लाइसेंस | कानूनी | बिना `entitled` के डेटा अस्वीकार |
| Repo public है | रणनीति सबको दिखती है | GitHub Settings में Private करें |
