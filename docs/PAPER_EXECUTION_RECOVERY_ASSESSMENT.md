# Paper Execution Recovery Assessment

## Scope

The recovery orchestrator provides a fail-closed assessment after a paper
execution process restart. It is deliberately an assessment gate, not an
automatic replay engine.

## Resume conditions

All of the following must be true before the decision reports that the paper
workflow may resume:

1. Ledger-to-audit reconciliation is consistent.
2. The durable kill switch is armed.
3. A recovery checkpoint has been independently validated.
4. An operator has explicitly approved recovery.
5. The assessment timestamp is timezone-aware.

Any failed condition denies resumption and returns explicit reasons.

## Safety boundary

The assessment does not replay orders, create fills, reset the kill switch,
repair audit history, or contact a broker. A positive assessment only means the
paper workflow may proceed to its normal per-proposal risk and human-approval
gates. It is not an order authorization.

## Production gaps

Checkpoint validation is supplied as an input and is not yet bound to a
versioned durable checkpoint store. Broker order/fill reconciliation, signed
operator identity, distributed recovery coordination, and production incident
handling remain separate implementation requirements.
