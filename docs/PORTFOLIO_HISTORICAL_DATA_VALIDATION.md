# Portfolio Historical Data Connector and Validator

## Status and boundaries
This milestone adds a read-only DhanHQ daily-history adapter and a provider-neutral fail-closed daily-bar validator. It does not connect to the user's Dhan account, verify an entitlement, download a real instrument master, or claim a production data feed. No credentials are stored in source control. Paper execution remains the only enabled mode.

## DhanHQ daily historical API
- Method: POST `https://api.dhan.co/v2/charts/historical`
- Headers: `access-token`; client ID is included for compatibility with Dhan's API access conventions.
- Required request fields: `securityId`, `exchangeSegment`, `instrument`, `expiryCode`, `oi`, `fromDate`, `toDate`.
- `toDate` is non-inclusive. The client accepts an inclusive end date and adds one day.
- Response arrays: `open`, `high`, `low`, `close`, `volume`, `timestamp`; `open_interest` is validated when returned.
- Dhan timestamp values are Unix epoch seconds; conversion is explicit to Asia/Kolkata before extracting the session date. The SDK uses `datetime.fromtimestamp(epoch, IST)`.
- Requests are chunked into bounded, non-overlapping windows and throttled.
- Errors are sanitized; tokens and response bodies are not copied into logs.

References:
- Dhan historical data endpoint documentation: https://dhanhq.co/docs/v2/historical-data/
- Official DhanHQ Python SDK timestamp conversion and historical data API: https://github.com/dhan-oss/DhanHQ-py
- Dhan support/API access: https://dhan.co/support/platforms/dhanhq-api/how-to-access-dhan-api/

## Instrument master
A dated security-master mapping is mandatory. Never guess a security ID from a symbol. Mapping needs symbol, security ID, exchange segment, instrument type, currency, derivative expiry code, and a common `source_as_of` date. The loader hashes the exact mapping file with SHA-256 and refuses stale registries when `require_current` is called. For futures, retain dated contracts; do not silently create continuous series. For options, retain expiry/strike/right in the canonical instrument key and include OI where available.

Dhan's documented daily history segments cover Indian exchange/index and commodity segments. This adapter does not assert that the same endpoint provides every global index, global FX pair, or all other market classes in the user's "all" coverage. Those require separately licensed/provider-specific adapters and documented valuation cut-offs.

## Adjustment and FX policy
- Cash-equity bars are not treated as corporate-action adjusted by default. Index and dated derivative contracts are eligible for the adjustment flag because they are not corporate-action-adjusted equity share series; dated futures must remain contract-specific and must not be silently stitched. Override the flag explicitly when the series policy requires it.
- The validator excludes unadjusted bars by default, requires a current dated instrument registry, and requires point-in-time FX for non-INR series.
- Currency conversion requires a point-in-time FX multiplier per bar; the adapter does not invent FX rates.
- Cross-market daily returns require a common valuation cut-off. Market close times differ; align with an explicit methodology before correlation/optimization.

## Daily data validation
The validator checks:
- positive finite close and FX values;
- verified data entitlement;
- explicit adjusted-price status;
- synthetic/test source rejection;
- duplicate daily sessions;
- minimum history length (N return observations require N+1 bars);
- identical valuation-date sets across selected instruments (prevents one-day versus multi-day return mismatches);
- optional expected exchange-session calendars supplied by a dated calendar source.

It never fills missing values, infers holidays, or silently removes duplicate rows. Missing sessions are a hard error when a calendar is supplied. Without a dated calendar, the validator rejects the data set; calendar completeness is never silently assumed.

## Enablement prerequisites
1. User must confirm Dhan Data API entitlement is active in the Dhan account.
2. Client ID and current access token must be supplied through server-side secret storage only.
3. A current, dated Dhan security master must be imported and mapped to canonical instruments.
4. Each data series needs currency and point-in-time FX; derivative series need expiry-aware contract identifiers.
5. Corporate-action adjustment must be independently evidenced before adjusted status can be enabled.
6. Run the same validator on imported data, archive the report, then permit it into the correlation/minimum-variance research pipeline.

## Tests
Unit tests use fake transport only; no network call, account token, or order endpoint is used. Run:
```bash
pytest tests/test_portfolio_history.py
ruff check src tests
```
