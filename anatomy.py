"""What is inside the agents, name by name, from the owner's file of 24 Dec 2026: 1 = runs in this app, .5 = partly, 0 = not here and why. The words say where. No language model runs in this app, and that is said wherever it matters."""
def T(k, s): return (k, [tuple([a.strip() for a in l.split("|")][:1] + [float(l.split("|")[1])] + [l.split("|")[2].strip()]) for l in s.strip().splitlines()])
NOLM = "ऐप में कोई भाषा वाला AI model नहीं चलता"
PARTS = [
T("36 Core Components", f"""Agent Identity Engine|1|हर एजेंट और engine की अपनी ID
Role Definition Engine|1|एक एजेंट, एक काम
Capability Registry|1|हर engine का काम, सूत्र और डेटा दर्ज
Permission Engine|1|किसी एजेंट के पास broker या password नहीं
Version Control Engine|1|GitHub commit और वज़न के version
Configuration Engine|1|जोखिम की सीमाएँ एक जगह, risk.py
Data Acquisition Engine|1|NSE, BSE, विदेशी भाव, ख़बरें
Data Validation Engine|1|पुराना, शून्य या अजीब भाव मना
Data Normalization Engine|1|सब भाव रुपये और एक ढाँचे में
Context Understanding Engine|1|बाज़ार का दौर, VIX, breadth
Feature Extraction Engine|1|69 order-book नाप और 30+ chart नाप
Signal Detection Engine|1|12 रणनीतियाँ और सूक्ष्म engines
Reasoning Engine|1|नियम, आँकड़े और बहस; {NOLM}
Planning Engine|1|शाम को अगले दिन की योजना
Hypothesis Engine|1|हर मास्टर एजेंट की रिपोर्ट में अनुमान
Probability Engine|1|जीत की संभावना, Bayes, Monte Carlo
Decision Engine|1|ENTRY, VETO या छोड़ा, वजह सहित
Explainability Engine|1|हर सौदे और फ़ैसले की वजह हिंदी में
Working Memory|1|शेयरों की ताज़ा 240 झलकें
Episodic Memory|1|हर सौदा और फ़ैसला database में
Semantic Memory|1|जाँची हुई रणनीतियों के नतीजे, model.json
Procedural Memory|1|निकास और stop के तय नियम
Knowledge Graph Engine|1|स्रोत → engine → एजेंट → विभाग का जुड़ा नक्शा; कौन रुके तो कौन रुकेगा
Retrieval Engine|1|मिलते-जुलते पुराने दौर और एजेंट खोज
Self-Criticism Engine|1|Bear Researcher हर सौदे के ख़िलाफ़ तर्क देता है
Verification Engine|1|Risk Guardian की 15 स्वतंत्र जाँच
Error Detection Engine|1|रुका हुआ स्रोत नाम से दिखता है
Calibration Engine|1|हर engine के अनुमान का 10 मिनट बाद मिलान
Performance Evaluation Engine|1|हर एजेंट का अलग खाता और R
Learning Engine|1|शाम को वज़न बदलता है, सिर्फ़ जाँच में बेहतर हो तो
Security Engine|1|लॉगिन, सीमित कोशिशें, CSP
Tool Execution Engine|1|सिर्फ़ डेटा पढ़ने वाले काम
Communication Engine|1|A2A टीम के संदेश
Resource Management Engine|1|NSE पर धीमी दर, रुकावट पर 10 मिनट आराम
Health Monitoring Engine|1|/health और जाँच वाला पन्ना
Audit & Provenance Engine|1|audit table और हर नतीजे का स्रोत"""),
T("20 Advanced Components", f"""Agent Cognitive Kernel|1|microlab.py सब engines चलाता है
World Model|1|Kalman + HMM से बाज़ार की हालत
Task Decomposition Engine|1|A2A में एक काम 8 विशेषज्ञों में
Dynamic Planning Engine|1|चलते बाज़ार में शिकारी नई योजना बनाता है
Meta-Reasoning Engine|1|एजेंट देखता है कि वह इस दौर में कैसा रहा है; कमज़ोर हो तो आधा जोखिम माँगता है
Causal Inference Engine|1|"कारण की जाँच" tool: बाकी बाज़ार रोककर एक का असर; पक्का कारण फिर भी साबित नहीं होता
Uncertainty Intelligence|1|हर नतीजे के साथ भरोसा और कमी
Active Learning Engine|1|हर एजेंट को पक्का जानने के लिए कितने सौदे और चाहिए
Information Gain Engine|1|कौन सी संख्या नतीजे के बारे में सबसे ज़्यादा बताती है, bits में
Adversarial Critic|1|Bear Researcher और उल्टे संकेत की जाँच
Independent Verifier|1|Institutional Activity Verification Agent
Temporal Intelligence|1|समय, expiry और दौर का असर
Adaptive Compute Router|1|चलते बाज़ार में हल्का काम पहले, भारी खोज रात को
Context Compression Engine|1|रोज़ की डायरी का छोटा सार, 400 दिन तक
Decision Provenance Engine|1|सौदे के साथ सब राय और जाँच सहेजी
Tool Reliability Engine|1|हर स्रोत का आख़िरी सफल समय
Agent Negotiation Engine|1|ऊपर के एजेंट जोखिम माँगते हैं; कुल सीमा से ज़्यादा हो तो सबका हिस्सा घटता है
Anomaly Intelligence|1|झटके, अजीब भाव और अजीब volume
Policy Enforcement Kernel|1|सीमाएँ risk.py और arena.py में; एजेंट नहीं बदल सकते
Autonomous Recovery Controller|1|स्रोत रुके तो दोबारा कोशिश, restart पर खाता fills से बनता है"""),
T("5 और Additions", f"""Agent Digital Twin|1|हर नया एजेंट पहले पुराने डेटा और अपने नकली खाते पर
Agent Reliability Score|1|मास्टर एजेंटों के आगे भरोसा अंक
Cognitive Architecture Testing|1|हर एजेंट की सोच, याददाश्त, योजना और जाँच की अलग परीक्षा; फेल हो तो ख़रीद बंद
Multi-Model Cross Examination|1|5 छोटे neural network और सीधी रेखा वाला model एक-दूसरे से जिरह करते हैं; बाहरी AI models नहीं
Intelligence Dependency Graph|1|कौन सा एजेंट किस engine और डेटा पर टिका, नीचे दिखता है"""),
T("Reasoning के 13 Micro-Modules", """Structured Reasoning|1|तय क्रम: डेटा, संकेत, बहस, जोखिम
Rule-Based Reasoning|1|12 रणनीतियाँ
Statistical Reasoning|1|IC, t, bootstrap
Causal Reasoning|1|हर घाटे की नापी हुई वजह
Probabilistic Reasoning|1|Bayes और N(d2)
Constraint-Based Reasoning|1|जोखिम की 15 शर्तें
Multi-Hypothesis Reasoning|1|absorption में breakout और पलटाव दोनों
Counterfactual Reasoning|1|जो सौदे नहीं लिए उनका भी हिसाब (shadow)
Temporal Reasoning|1|दिन, हफ़्ता, महीना साथ
Evidence-Based Reasoning|1|हर राय के साथ आँकड़ा
Uncertainty Estimation|1|नमूने कम हों तो भरोसा कम
Contradiction Detection|1|मास्टर एजेंट में उल्टे engines की गिनती
Confidence Calibration|1|सटीकता से भरोसा"""),
T("Data के 12 Micro-Modules", """Schema Validation|1|कॉलम और संख्या की जाँच
Missing Data Detection|1|अधूरी NSE फ़ाइल मना
Duplicate Detection|1|दोहराई झलक हटती है
Outlier Detection|1|22% से बड़ा उछाल मना
Data Drift Detection|1|हाल के सौदे बनाम पुराने
Timestamp Synchronization|1|NSE का समय और मिलने का समय
Corporate Action Adjustment|1|split और bonus
Data Provenance|1|हर नतीजे पर स्रोत और समय
Source Reliability Scoring|1|स्रोत का अंक
Cross-Source Reconciliation|1|NSE और BSE के बंद भाव 3% से ज़्यादा अलग हों तो अगले सत्र में ख़रीद बंद
Survivorship Bias Detection|1|टेस्ट में बंद हो चुकी कंपनियाँ भी
Look-Ahead Bias Detection|1|अगले दिन के खुलने पर एंट्री"""),
T("Memory के 12 Micro-Modules", """Short-Term Memory|1|ताज़ा झलकें
Long-Term Memory|1|database
Working Context|1|आज की योजना
Event Memory|1|audit और घोषणाएँ
Strategy Memory|1|रणनीति के नतीजे
Failure Memory|1|हारे सौदे और सबक
Success Memory|1|जीते सौदे और सबक
Retrieval Ranking|1|सबसे मिलते-जुलते 15 दौर
Memory Consolidation|1|रोज़ शाम engines का रिकॉर्ड जोड़ना
Memory Expiration|1|पुराना रिकॉर्ड धीरे-धीरे हल्का
Knowledge Versioning|1|वज़न के version
Contradictory Memory Resolution|1|BIC से जाँच: बदलाव असली है तो नई याद, वरना पूरा रिकॉर्ड"""),
T("Self-Correction के 10 Micro-Modules", """Prediction vs Actual Comparison|1|10 मिनट बाद मिलान
Error Classification|1|stop, ट्रेंड टूटना, समय, रुकावट
Root Cause Analysis|1|हर घाटे की वजह सात नापी हुई वजहों में से
Confidence Recalibration|1|शाम को
Strategy Regression Testing|1|हर रात पुराने दिनों पर दोबारा
Agent Performance Drift|1|हाल के 30 सौदे
Tool Failure Recovery|1|अगली बार फिर कोशिश
Data Quality Recovery|1|नया भाव आने तक सौदा नहीं
Controlled Parameter Updates|1|बेहतर साबित हो तभी
Rollback Mechanism|1|नया वज़न कमज़ोर निकले तो पुराना वापस"""),
T("Security के 12 Micro-Modules", f"""Agent Authentication|1|दूसरी ऐप की अलग key
Role-Based Access Control|1|मालिक, और सिर्फ़ पढ़ने वाली ऐप
Attribute-Based Access Control|1|एजेंट, काम, बाज़ार, शेयर और परीक्षा देखकर अनुमति
Tool Allowlisting|1|तय स्रोत ही
API Secret Isolation|1|keys code में नहीं
Prompt Injection Detection|1|ख़बर में आदेश जैसा text मिले तो अलग रखकर दर्ज होता है
Untrusted Data Isolation|1|बाहर का text सिर्फ़ दिखता है
Sandboxed Execution|1|बाहर का code चलता ही नहीं; ऐप के अपने सूत्र भी सीमित नामों की सूची से
Rate Limiting|1|लॉगिन और NSE दोनों पर
Budget Limits|1|कोई पैसे वाली API नहीं
Kill Switch|1|दो बटन
Immutable Audit Records|1|हर रिकॉर्ड पर जुड़ी हुई मुहर; एक अक्षर बदले तो दिखता है"""),
T("हर सूक्ष्म एजेंट के 12 अंदरूनी हिस्से", """Raw Event Collector|1|microdata.py
Event Normalizer|1|एक ढाँचा
Sequence Validator|1|उल्टा क्रम मना
State Reconstruction Engine|1|fills से सौदों की किताब दोबारा; order book झलकों से, हर order वाली नहीं
Feature Extractor|1|flow()
Pattern Recognition|1|absorption, sweep, iceberg जैसे निशान
Statistical Model|1|micromath.py
Counterfactual Simulator|1|रुके हुए limit order की नकल
Evidence Validator|1|उल्टे सबूत गिनना
Risk Interface|1|नाज़ुक किताब हो तो सूक्ष्म एजेंट सौदा नहीं लेता
Alert Generator|1|पाँच हालात की चेतावनी
Performance Evaluator|1|10 मिनट बाद सही या ग़लत"""),
T("Agent-to-Agent संदेश और साथ काम", """Message ID, Task ID|1|हर A2A काम की ID
Sender ID, Receiver ID|1|हर संदेश में दोनों; अनजान नाम मना
Timestamp, Expiry|1|समय और वैधता
Data Reference, Evidence|1|आँकड़ा और स्रोत
Confidence, Risk Flag, Version|1|रिपोर्ट में
Sequential और Parallel Collaboration|1|रात का क्रम, दिन में साथ-साथ
Hierarchical Delegation|1|मास्टर → एजेंट → engine
Peer Review और Adversarial Debate|1|Bull बनाम Bear
Independent Verification|1|अलग जाँच एजेंट
Consensus Formation|1|A2A में कम से कम 6 सहमत
Specialist Escalation|1|मुख्य एजेंट तक
Human Approval|1|हाँ/नहीं का बटन; Paper में आपके आदेश से एजेंट बिना पूछे ले सकता है
Risk-Based Rejection|1|जोखिम और ख़बर वाले रोक सकते हैं"""),
T("Strategy Factory: 18 कदम", """Market Condition Detection|1|दौर और breadth
Opportunity Hypothesis|1|संकेत
Strategy Family Selection|1|ML score
Mathematical Formula Generation|1|ऐप खुद सूत्र बनाकर अनदेखे दिनों पर परखता है
Entry Rule Construction|1|अगला खुला भाव
Exit Rule Construction|1|ट्रेंड टूटने पर
Stop Loss Calculation|1|ढाँचा और ATR
Position Sizing|1|जोखिम से
Greeks Calculation|1|ऑप्शन में
Transaction Cost Modeling|1|पूरा टैक्स और slippage
Historical Backtesting|1|2013–26
Walk-Forward Testing|1|हर साल पिछले सालों से
Out-of-Sample Validation|1|हाँ
Monte Carlo Testing|1|bootstrap
Regime Robustness Testing|1|तीन दौर अलग
Paper Trading|1|चालू
Performance Attribution|1|एजेंट के हिसाब से
Approval for Promotion|1|असली पैसे से पहले 'तैयारी' की शर्तें"""),
T("Execution Governance और Promotion Gates", """Paper Trading Default|1|असली order का code ही नहीं
Independent Risk Veto|1|risk.py
Broker API Permission Isolation|1|कोई broker जुड़ा नहीं
Pre-Trade Validation|1|15 जाँच
Duplicate Order Prevention|1|एक key, एक order
Position Reconciliation|1|हर बार fills से
Stop Loss Monitoring|1|हर 8 से 30 सेकंड
Kill Switch|1|दो
Daily Reconciliation|1|जाँच वाले पन्ने में
Full Audit Trail|1|audit
Research → Validated → Paper Approved|1|अभी यहीं तक
Monitored → Live Eligible|.5|Monitored की शर्तें हर एजेंट पर लगती हैं; Live Eligible आपकी और SEBI/broker की मंज़ूरी तक बंद"""),
T("परीक्षण", f"""Unit और Integration Tests|1|tests फ़ोल्डर
Contract Tests|1|हर engine का ढाँचा
Data Quality Tests|1|ख़राब झलक मना
Security Tests|1|बिना लॉगिन कुछ नहीं दिखता
Recovery और Feed Failure Tests|1|स्रोत बंद करके देखा
Regression Tests|1|हर बदलाव पर
Risk Guardian Veto और Kill Switch Test|1|हाँ
Duplicate Order Prevention Test|1|हाँ
Out-of-Sample, Regime, Cost और Slippage Testing|1|जो दिन के भाव से जाँचा जा सकता है
Queue Fill Simulation|1|limit order की नकल
False Positive Analysis|1|live सटीकता से
Historical Event Replay|1|अपनी रिकॉर्ड की हुई झलकों से, 28 दिसंबर 2026 से
Tick-by-Tick Reconstruction|0|हर order की पुरानी फ़ाइल NSE पैसे लेकर देता है
Exchange Timestamp Validation|1|हाँ
Latency Stress और Load Tests|1|20 साथ चलते धागों पर जाँचा; देरी नापी जाती है
Hallucination और Prompt Injection Tests|1|नकली हुक्म की परीक्षा, और दिखाए नंबर दूसरे स्रोत से मिलाना; {NOLM}
Disaster Recovery Test|1|रोज़ backup, उसे खोलकर मिलान; नए server पर लौटाकर जाँचा"""),
T("20 Registries", """R-01 Universal Agent Registry|1|लाइब्रेरी: 18,000+ नाम
R-02 Sub-Agent Registry|1|42 मास्टर और research एजेंट
R-03 Micro-Engine Registry|1|इसी पन्ने की सूची
R-04 Algorithm Registry|1|हर engine का तरीका
R-05 Formula Registry|1|सूत्र
R-06 Data Source Registry|1|स्रोत और ताज़गी
R-07 Feature Registry|1|order-book नाप
R-08 Model Registry|1|model.json
R-09 Strategy Registry|1|रणनीतियाँ
R-10 Institutional Pattern Registry|1|पाँच हालात
R-11 Execution Algorithm Registry|1|VWAP, TWAP, POV, Almgren-Chriss
R-12 Risk Rule Registry|1|15 नियम
R-13 Evaluation Benchmark Registry|1|random चुनाव से तुलना
R-14 Knowledge & Memory Registry|1|database
R-15 Security & Permission Registry|1|10 सुरक्षा नियम
R-16 Agent Dependency Registry|1|नीचे का नक्शा
R-17 Test & Validation Registry|1|जाँच वाला पन्ना
R-18 Performance Attribution Registry|1|मुकाबला
R-19 Data Entitlement Registry|1|सब सार्वजनिक डेटा; NSE का licensed feed नहीं
R-20 Version & Change Registry|1|GitHub"""),
T("12 Advanced Systems, 5 Grandmaster, 10 Engines", f"""Multi-Agent Orchestration System|1|engine.py
Agent Knowledge Graph|1|स्रोत से विभाग तक का जुड़ा नक्शा
Multi-Agent Debate & Consensus Engine|1|Bull-Bear और A2A
Agentic Research & Discovery Engine|1|रणनीति का कारखाना: रोज़ नए सूत्र, कड़ी परीक्षा, पास हो तभी paper खाता
Strategy Evolution & Auto-Generation Engine|1|रणनीति का कारखाना: रोज़ नए सूत्र, कड़ी परीक्षा, पास हो तभी paper खाता
Market Digital Twin & Scenario Simulation|1|Monte Carlo, stress, पुराने दिन दोबारा
Continuous Learning & Evolution Engine|1|वज़न, shadow, rank
Independent Risk Guardian Network|1|risk.py
Market Intelligence Fusion Engine|1|सूक्ष्म score और A2A
Autonomous Decision & Execution Engine|1|Paper में
AI Governance, Audit & Self-Correction Engine|1|audit और वापसी
Portfolio & Capital Intelligence Engine|1|जोखिम के हिसाब से पूँजी
Autonomous Financial Research Lab|1|रणनीति का कारखाना: रोज़ नए सूत्र, कड़ी परीक्षा, पास हो तभी paper खाता
Evolutionary Strategy Intelligence|1|रणनीति का कारखाना: रोज़ नए सूत्र, कड़ी परीक्षा, पास हो तभी paper खाता
Counterfactual Intelligence Engine|1|जो नहीं लिया उसका हिसाब
Distributed Intelligence Swarm|1|डेटा, रणनीति, जोखिम, निगरानी अलग धागों में
Financial Intelligence Command Center|1|एजेंट पन्ना
Market Regime Intelligence|1|HMM, breadth
Institutional Footprint Intelligence|1|Whale विभाग
Opportunity Discovery|1|मौका शिकारी
Probability Intelligence|1|Bayes, N(d2)
Strategy Generation Factory|1|रणनीति का कारखाना: रोज़ नए सूत्र, कड़ी परीक्षा, पास हो तभी paper खाता
Strategy Selection Engine|1|ML ranker
Portfolio Optimization|1|न्यूनतम जोखिम वाला मेल, जानकारी के लिए
Risk Intelligence|1|EVT, stress
Execution Intelligence|1|spread, असर, कतार
Performance Attribution|1|एजेंट के हिसाब से""")]
def view(): return [dict(n=n, rows=[list(r) for r in R]) for n, R in PARTS]
def count(): a = [r[1] for _, R in PARTS for r in R]; return dict(n=len(a), on=sum(x == 1 for x in a), part=sum(x == .5 for x in a), no=sum(x == 0 for x in a))
