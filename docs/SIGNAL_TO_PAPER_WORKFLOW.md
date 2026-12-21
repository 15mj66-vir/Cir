# Strategy signal to paper proposal workflow

This workflow is a research and paper-execution chain. It does not expose a live broker route.

## Ordered gates

1. **Market-data eligibility** — FeedRouter and data-quality checks validate instrument identity, venue, entitlement, provenance, freshness, sequence continuity and book integrity.
2. **Completed-bar integrity** — reject future-dated bars and timestamps that are not strictly increasing before regime classification.
3. **Microstructure and regime** — calculate visible-book/order-flow features and classify the completed-bar regime. These are descriptive measurements, not proof of institutional intent.
4. **Strategy candidate** — a strategy may return a signal candidate or no signal. A candidate is not an instruction to trade.
5. **Signal-specific risk binding** — the validation layer checks that the RiskRequest exactly matches the signal side, entry, derived stop and lot size. It recalculates the deterministic risk result and compares it with the upstream market-pipeline result.
6. **Paper proposal construction** — only an accepted candidate with a matching risk-approved quantity can become a paper-only TradeProposal. Lot size is bound to risk-approved units.
7. **Human decision** — the proposal hash, expiry and approver identity are checked. Only an explicit human Yes can authorize paper submission; No is final for that proposal.
8. **Paper broker gates** — current quote quality, 0.5% planned-risk cap including estimated costs, portfolio limits, instrument checks, approval freshness and kill-switch state are checked again.
9. **Audit and state** — approval and broker actions are recorded in the hash-chained audit log; paper state is persisted in SQLite.

## Retry semantics

A temporary market-data failure during a Yes decision does not consume the pending proposal. The same unexpired proposal may be retried after fresh eligible data arrives. A No decision consumes the proposal immediately. A successful paper submission consumes it once the broker accepts it. The API serializes decisions under its process-local lock; multi-process deployment still needs shared transactional coordination.

## Non-negotiable boundaries

- ₹20,00,000 is simulated capital only.
- Planned risk is capped at 0.5% per trade, including estimated costs. This is not a guarantee on realized loss; gaps, slippage, outages and failed exits can exceed the plan.
- No missing, stale, unordered, future-dated, unentitled or identity-mismatched market data can pass the gates.
- No AI agent can self-approve or bypass deterministic risk.
- No live order placement or broker trading permission is included in this workflow.
- Strategy definitions are hypotheses until independently validated with point-in-time data, out-of-sample tests and forward paper evidence.
