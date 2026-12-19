# DhanHQ read-only quote adapter

Status: implementation branch only. No Dhan account token has been verified and no live request has been made.

## Scope and safety

- Implements only Dhan's REST market-depth quote endpoint: POST https://api.dhan.co/v2/marketfeed/quote.
- Exposes the existing MarketDataFeed protocol as one-instrument snapshot events.
- Contains no order placement, modification, cancellation, portfolio mutation, or live execution method.
- Credentials are accepted only by the server-side adapter constructor. Never commit them or pass them in prompts/logs.
- Data entitlement is **not inferred from successful authentication**. The adapter defaults entitlement to false. Set entitlement_verified=true only after the account's Data API entitlement has been separately checked.
- The REST snapshot response does not carry a distinct exchange event timestamp for each depth snapshot. The adapter uses local UTC receive time for event_time and received_at; this is explicitly a capture timestamp, not exchange tick time.
- Dhan's REST Market Quote endpoint is rate-limited to one request per second. The adapter spaces requests by at least 1.05 seconds.

## Instrument mapping

Supply a current, dated instrument-master mapping from canonical instrument ID to:
- Dhan security ID
- Dhan exchange segment (IDX_I, NSE_EQ, NSE_FNO, NSE_CURRENCY, BSE_EQ, BSE_FNO, BSE_CURRENCY, MCX_COMM)
- canonical venue (NSE, BSE, MCX)

The adapter rejects unsupported or mismatched segment/venue mappings. It does not guess a security ID from a symbol.

## Validation

All tests use an injected fake transport. They verify response normalization, entitlement fail-closed behavior, unsupported instruments, malformed/one-sided depth, and absence of order methods. No real token or network request is used.

## Important data limitations

Dhan's WebSocket live feed is a separate streaming interface. Dhan support describes its feed as event-based snapshot data delivered second-by-second, not exchange tick-by-tick data. The REST quote endpoint is a point-in-time snapshot and must not be represented as tick-by-tick or a continuous event archive.

## References checked 20 Dec 2026

- DhanHQ developer docs: https://docs.dhanhq.co/api/v2/guides/live-market-feed
- Official DhanHQ Python SDK: https://github.com/dhan-oss/DhanHQ-py
- Dhan support clarification on feed granularity: https://blog.dhan.co/support/platforms/dhanhq-api/does-dhan-websockets-and-api-s-provide-tick-by-tick-market-data/
- Market Quote request/response schema reference: https://github.com/marketcalls/dhan-api-docs/blob/main/14-market-quote.md

The account owner must verify the current Data API subscription/entitlement and token status before enabling the adapter for real account data.
