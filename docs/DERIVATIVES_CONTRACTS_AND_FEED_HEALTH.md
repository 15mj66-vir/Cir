# Derivatives Contract Validation and Feed Health

## Derivatives contracts

`DerivativeContract` makes expiry, underlying ID, contract kind, and option type/strike explicit. Validation resolves both derivative and underlying against the imported master, blocks expired contracts, checks segment/kind consistency, requires same exchange and validates option strike tick alignment.

This is a normalized contract validation layer, not a live NSE/BSE/MCX instrument downloader. Exchange-specific expiry calendars, holiday adjustments, symbol grammar, weekly/monthly listing rules, and contract multiplier changes still require versioned source adapters and authoritative master data. The underlying mapping is explicit; it is never guessed from a symbol string.

## Feed health

The feed health state machine classifies heartbeat age as HEALTHY, DEGRADED, or DOWN. Missing, stale, and materially future-dated heartbeats are DOWN. Only HEALTHY permits new proposal creation; degraded/down must block new risk-taking proposals. Existing open positions still require independent protective monitoring and broker/exchange connectivity controls.

This component assesses heartbeat metadata only. Production adapters must additionally validate authentication, sequence gaps, reconnect state, exchange timestamps, packet loss, depth completeness and source entitlement. No live feed or broker connection is created by this code.
