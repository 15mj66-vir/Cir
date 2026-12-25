# MCX live market-data activation via DhanHQ v2

## Scope and safety

This activates a **read-only** MCX market-data path in Akhand Arth. It does not enable order placement or live execution. The existing Dhan v2 adapter already recognizes the `MCX_COMM` exchange segment and maps it to the shared `Venue.MCX` contract.

Dhan WebSocket delivery is event-based snapshot data (roughly second-by-second), not exchange tick-by-tick or microsecond data. Do not label it as tick-by-tick.

## Entitlement

The account owner has confirmed that the Dhan Data API subscription is active. The hosting service must still verify entitlement at connection time; the client must be initialized with `entitlement_verified=True` only after the active subscription is confirmed for the same Dhan account/client ID.

## Required server-side settings

Provide these only to the trusted hosting environment (Floot server or the approved backend secret manager), never in browser code, GitHub, logs, screenshots or chat:

- `DHAN_CLIENT_ID`: Dhan client ID.
- `DHAN_ACCESS_TOKEN`: current Dhan access token; rotate/refresh according to Dhan's token lifecycle.
- `DHAN_DATA_API_ENTITLEMENT_VERIFIED=true`: set only after checking the account's active Data API subscription.
- A reviewed instrument mapping file containing canonical instrument name, numeric Dhan security ID, and exchange segment `MCX_COMM`.

Do not guess security IDs from symbols. Obtain them from the current Dhan instrument master and validate contract expiry, lot size and symbol identity before subscribing.

## MCX instrument mapping example (illustrative placeholders only)

```json
{
  "instruments": [
    {
      "instrument_id": "MCX:<canonical-contract-id>",
      "security_id": "<verified-numeric-dhan-security-id>",
      "exchange_segment": "MCX_COMM",
      "venue": "MCX"
    }
  ]
}
```

Replace every placeholder using the current official Dhan instrument master. Never subscribe to placeholder IDs.

## Connection and acceptance gates

1. Load credentials from server-side secrets.
2. Load and validate the current MCX instrument master; reject expired or ambiguous contracts.
3. Create `DhanWsInstrument` entries with `exchange_segment="MCX_COMM"` and `venue=Venue.MCX`.
4. Initialize `DhanWebSocketClient` with the verified account credentials and entitlement flag.
5. Subscribe only to explicitly selected MCX contracts; respect the provider's per-message and per-connection limits and account-wide connection limit.
6. Run the feed through `DhanStreamPump` and the existing data-quality checks.
7. Verify a live packet's security ID, segment code, positive LTP, bid/ask depth, freshness, sequence continuity, and instrument/expiry mapping.
8. Confirm the canonical event reaches the shared Market Data Engine and is visible to downstream MCX analytics.
9. Keep the feed marked **connected only after** an authenticated live session and valid live packet are observed. Synthetic tests do not count as live connectivity evidence.

## Required status fields

Expose these operational states separately:

- `subscription_status`: user-confirmed active / inactive / unknown.
- `authentication_status`: connected / rejected / expired / unknown.
- `feed_status`: receiving / stale / disconnected / unknown.
- `instrument_mapping_status`: verified / incomplete / rejected.
- `data_quality_status`: eligible / blocked, with reasons.
- `last_packet_received_at`: server-side UTC timestamp.
- `last_live_instrument_id`: canonical instrument identifier, not credentials.

## Known limitations

- No real account session or live packet has yet been validated by this repository change.
- Dhan's feed is not a tick-by-tick exchange archive.
- The current event bus is in-process; durable outbox/replay and production reconnect supervision remain separate readiness gates.
- MCX depth, OI and other fields must be treated as available only when the actual packet and account entitlement supply them.
- No broker order routes are introduced.
