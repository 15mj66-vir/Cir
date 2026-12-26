# Paper Trade Lifecycle V1

## Entry path

1. Require the persistent kill switch to be `ARMED`.
2. Require an unused explicit YES paper approval receipt.
3. Run the existing pre-fill portfolio risk recheck.
4. Simulate a fill from caller-supplied price, lot size, slippage and costs.
5. Post the simulated fill to the FIFO paper accounting ledger.
6. Reconcile cash and open quantities and optionally record hash-chained audit evidence.

## Exit path

1. Accept a review-only `PaperExitProposal`.
2. Require an explicit position-bound YES exit approval.
3. Use caller-supplied exit price and costs; post a FIFO SELL event.
4. Reconcile the accounting ledger and record audit evidence.

## Safety boundaries

This service is paper-only. It does not call a broker, obtain live prices,
submit orders, or guarantee stop execution prices. A kill-switch BLOCKED state
prevents new entries. Existing positions remain in accounting until an
explicitly approved paper exit is posted. A simulated exit is not a real fill.

## Failure handling

Entry approval request IDs are persisted in the accounting database. A request
is claimed before fill simulation and marked consumed after the accounting BUY
is posted. A pre-post failure releases the claim so the same approved request
can be retried. If the process stops after the BUY is posted but before the
claim is marked consumed, the claim remains fail-closed and must be reconciled
manually; the service will not automatically replay it.

Duplicate exits are blocked by checking the remaining open quantity and by the
accounting event's unique ID. Audit append failures after an accounting post
must be treated as an evidence incident: the accounting event may already be
committed, so do not blindly replay the operation.
