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
