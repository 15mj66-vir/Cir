"""25 Dec 2026: names that waited for paid data or a GPU, looked at once more for a free way. `status:place : names`, applied to the finished list, so nothing is entered twice.
i = now measured by a tool. c = needs every single order: runs on real Bitcoin orders (orders.py), not on NSE. s = a named program that is not installed, whose job an own tool already does; it is counted apart and never as running. d and b = still closed, moved to where the reason is right."""
NOW = {}
for ln in """
i:hold : Promoter Activity Tracker; Mutual Fund Activity Tracker
i:rebal : Index Rebalance; Index Rebalance Tracker; Rebalancing Event Engine; Institutional Rebalancing Radar; ETF और Index Rebalance Impact
i:etf : ETF Creation/Redemption Monitor; ETF Flow Intelligence; Redemption Pressure
i:lend : Borrow Availability Monitor; Securities Lending Monitor; Short Sale Availability
i:early : Pre-market Scan
i:curve : Commodity Curve Intelligence; Calendar Spread Liquidity
i:result : Post-Earnings IV Flush; Event-to-Volatility Response
i:habit : Spread Seasonality; Depth Seasonality
i:replay : Historical Event Replay; Counterfactual Replay; Snapshot Recovery Engine
i:xray : MC-021 Spread Decomposition; MC-026 Cross-Impact Network; NM-015 Trade-Quote Lead-Lag; Cross-Queue Dependency Model; Multi-Dimensional Queue Dynamics
i:closing : Closing Auction; Closing Auction Imbalance
i:pcmci : V7-001 Causal Market Graph; V7-002 Causal Graph Learning; V7-015 Causal Validation; Multi-Time-Scale Causal Graph; Market Causality Graph; Options-to-Spot Causality; Causal Portfolio Intelligence
i:gauss : Gaussian Process; Bayesian Optimization
i:brains : Monte Carlo Dropout; Bayesian Neural Network; Deep Ensembles; Multi-Model Cross Examination
i:like : Vector Memory; Market State Embedding
i:uplift : Causal Forests
i:factory : Agentic Research & Discovery Engine; Strategy Evolution & Auto-Generation Engine; Autonomous Financial Research Lab; Evolutionary Strategy Intelligence; Strategy Generation Factory
i:settle : Contradictory Memory Resolution; State Reconstruction Engine
i:guard : Hallucination और Prompt Injection Tests
i:words : Earnings Call AI; Earnings Language Shift
i:outside : Satellite Data; Shipping Data; Web Traffic
i:stress : Funding Stress Intelligence; Global Options Intelligence
i:deals : Institutional Execution Style; Portfolio Flow Reconstruction
i:whole : Universal Financial Intelligence; Market Causal Superintelligence; Autonomous Financial Operating System
i:mcp : MCP
s:pcmci : PCMCI / Tigramite; Causal-TS
s:cause : DoWhy; DoWhy / EconML
s:uplift : EconML
s:gauss : GPyTorch; Optuna
s:brains : scikit-learn
s:like : Qdrant
s:flow : JIDT / IDTxl
s:joint : dit
s:change : ruptures; River
s:arch : arch library
s:hidden : hmmlearn; pomegranate
s:state : Regimes Package
s:move : Market Behaviour Prediction Model
s:evolve : DEAP; PySR
s:factory : RD-Agent
s:game : OpenSpiel; PettingZoo
s:twin : ABIDES; MarketSim
s:fill : HftBacktest
s:proof : MlFinLab
s:port : PyPortfolioOpt
s:folio : Convex Optimization
s:score : QuantStats
s:iv : QuantLib
s:know : Neo4j
s:ops : Prometheus; OpenTelemetry
s:regis : MLflow
s:events : V7-003 Counterfactual
c:olife : MC-009 Order Age Distribution; MC-011 / NANO-006 Cancel Hazard; MC-013 Order Size Transition; MC-014 / NM-013 Price Level Migration; MC-015 Order Re-entry; NM-007 Order Lifetime Clustering; NM-008 Partial Fill; NM-011 Cancel-Replace Sequence; NM-012 Order Size Fragmentation; NANO-001 Order Birth-Time; Order Lifetime Distribution; Partial-Fill Sequence; Repricing Behaviour; Order Migration Tracker; Post-Cancel Price Response; Conditional Cancellation Model; Order Size Distribution Model; NANO-002 Order Lifetime; NANO-003 Order Death Classification; NANO-008 Partial Execution Sequencer
c:oqueue : MC-016 / NM-006 Queue Competition; NM-001 Queue Position Transition; NM-005 Priority Loss Detector; Queue Priority Transition; Order Competition; Queue-Reactive Model; State-Dependent Arrival; Order Book Reconstruction; Full Order Book Reconstruction; NANO-007 Priority Transition; NANO-014 Queue Competition Index; NANO-017 Execution-to-Replenishment
c:oflow : MC-003 Event Sequence Causality; NM-009 / NANO-010 Event Interarrival; NM-010 Order Burst; NM-014 Event Synchronization; Marked Hawkes; Multivariate Point Process; Clock Synchronization; Feed Handler; Message Traffic Intelligence; Micro-Time Consistency; Event Sequence Anomaly; Event Interarrival Distribution; Order-Trade Synchronization; Multi-Level Event Dependency; Event Intensity Regime Detector; NANO-016 Quote-to-Trade Latency; NANO-019 Message Rate Anomaly; Event Sequence Reconstruction; Event Causal Graph Reconstruction; Trade Timing Anomaly; NANO-018 Event Intensity Transition; Market Event Causal Graph
c:ometa : Parent-Order Clustering; Child-Order Sequence Matching; Metaorder Completion Probability; Metaorder Reversal; Parent-Order Hypothesis; Child-Order Rhythm Analyzer; Child Order Clustering; Metaorder Confidence Calibration
c:osurv : MC-033 Abnormal Order Pattern; MC-034 Layering Surveillance; MC-035 Spoofing Surveillance; MC-036 Wash Trading Surveillance; MC-040 Surveillance Evidence Builder; Quote Stuffing Anomaly; Wash-Trade Detection; Market Integrity Evidence Builder; Unrealistic Price Orders; Persistent Noise Creators
d: : Tick-by-Tick Reconstruction
b: : Monitored → Live Eligible
""".strip().splitlines():
    a, b = ln.split(" : ", 1); st, p = a.split(":")
    for n in b.split("; "): NOW[n] = [st, p.strip()]
def apply(G):
    """Give the listed names their new status. A name here that is not in the list is a mistake and stops the start."""
    left = dict(NOW)
    for g in G:
        for r in g["rows"]:
            if r[0] in left: r[1:] = left.pop(r[0])
    assert not left, sorted(left); return G
