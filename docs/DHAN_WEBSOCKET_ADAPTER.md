# DhanHQ v2 read-only WebSocket adapter

Status: code and offline parser tests are present on the integration branch. No live Dhan account connection has been attempted.

## What is implemented

- Read-only v2 WebSocket connection to `wss://api-feed.dhan.co`.
- Explicit instrument-to-security-ID and exchange-segment mapping; no symbol guessing.
- Full packet subscription mode (request code 21), batched at no more than 100 instruments per message.
- Maximum 5,000 mapped instruments per connection.
- Little-endian parser for Dhan's 162-byte full response packet, including last price, last-trade time, volume, OI, OHLC and five depth levels.
- Mapping of depth into the shared `DepthSnapshot` contract, with local capture timestamp and explicit entitlement provenance.
- Entitlement fail-closed gate, sanitized connection/receive errors, and redacted object representation.
- No order, modify, cancel, portfolio mutation or execution methods.

## Important feed-granularity limitation

Dhan support clarifies that its WebSocket delivery is event-based snapshot data on a roughly second-by-second basis, not exchange tick-by-tick data. Do not use this adapter as a claim of microsecond or tick-by-tick market capture. The packet's last-traded-time field is retained separately; the normalized depth event timestamp is the local receive/capture time, not an asserted exchange timestamp.

## Operational limits and safety

- Dhan documentation/SDK describes up to five concurrent WebSocket connections per user and up to 5,000 instruments per connection.
- Subscription requests are split into groups of at most 100 instruments.
- This client enforces the per-connection instrument limit, but cannot enforce the account-wide five-connection limit across independent processes.
- Data API entitlement must be verified separately; a valid token alone is insufficient. Dhan may disconnect with an entitlement error.
- The v2 token is supplied in the WebSocket query string as required by the provider. Never log the connection URL or include it in diagnostics; configure transport logging to redact query strings.
- No automatic reconnect is included. The hosting service must use bounded backoff, detect stale data, and stop dispatching stale snapshots.
- Full-depth support and instrument availability are subject to the user's current Dhan account entitlement and provider limits.

## Tests

Offline tests use a fake socket and synthetic binary packets. They cover packet layout, invalid frames, subscription batching, entitlement gating, instrument identity, disconnect codes, socket cleanup, and credential redaction. No real Dhan credentials or network session were used.

## References checked 20 Dec 2026

- [DhanHQ v2 Live Market Feed](https://docs.dhanhq.co/api/v2/guides/live-market-feed)
- [DhanHQ Python SDK marketfeed implementation](https://github.com/dhan-oss/DhanHQ-py/blob/main/src/dhanhq/marketfeed.py)
- [Dhan support clarification: WebSocket is not tick-by-tick](https://blog.dhan.co/support/platforms/dhanhq-api/does-dhan-websockets-and-api-s-provide-tick-by-tick-market-data/)

The next integration gates are a durable event outbox/replay layer, provider-approved captured-frame verification, and a live connection test using only a server-side token with confirmed Data API entitlement. The current event bus is in-process and is not a production durable queue.

## Sequence continuity semantics (important)

The v2 full-packet layout parsed here does not expose a provider-issued per-instrument sequence number. The adapter therefore assigns a local receive ordinal per instrument and connection instance. The stream pump rejects duplicate, out-of-order, or skipped ordinals produced by its injected client, and advances the ordinal only after the event publisher accepts the event. This protects the local bridge from client-level discontinuity, but **does not prove that no upstream Dhan WebSocket packet was lost**. A reconnect creates a new local sequence epoch; sequence values must not be compared across connection instances. Upstream gap detection remains unavailable unless Dhan supplies a documented source sequence/continuity marker or a separately verified recovery mechanism.

## Current entitlement constraint

No live connection is attempted by this repository port. Dhan's support page currently describes Data APIs (including live WebSocket feed access) as a ₹499/month subscription plus applicable taxes. This project does not subscribe, debit an account, or request credentials. The host must only enable a read-only session after the account owner independently confirms existing entitlement; otherwise the adapter rejects connection before opening a socket.
