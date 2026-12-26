# Official Exchange Source Catalogue

## Scope
`exchange_source_registry.py` records verified official exchange entry points
for NSE, BSE and MCX and provides a fail-closed entitlement gate. It is a
source catalogue, not a downloader or parser. No web scraping, undocumented
endpoint discovery, API key collection, or live feed connection is performed.

## Source discovery findings

- **NSE calendar:** official circular NSE/CMTR/71775 (2025-12-12), 2026
  capital-market holidays. The circular is a PDF. No detached digital-signature
  mechanism was identified in the reviewed publication.
- **NSE market data:** official product catalogue describes Level 1, Level 2,
  Level 3 and tick-by-tick feed products; tick-by-tick includes full order-book
  information and uses contracted delivery/connectivity.
- **NSE historical data:** official subscription catalogue describes EOD and
  historical data products. Access and use are governed by the NSE Data usage
  policy and relevant subscriber agreement.
- **BSE data:** official Self Data Feed portal describes registration/KYC,
  data-plan selection, pricing/agreement and payment before access. BSE tariff
  material lists real-time, delayed, EOD and historical data products.
- **BSE calendar:** a stable, official 2026 holiday-calendar endpoint was not
  independently verified in this research pass. The registry deliberately
  leaves it unset rather than substituting a third-party source.
- **MCX calendar:** official Trading Holidays page publishes session-specific
  morning/evening holiday status, including days when only one session is closed.
- **MCX historical data:** official Historical Data page is interactive and
  requires instrument/segment/date selection. No documented public API was
  verified from the reviewed page.
- **MCX data usage:** official policy page is recorded for review before data
  ingestion. Subscription terms and product-specific entitlements still need
  confirmation.

## Entitlement gate
`validate_data_entitlement` blocks access unless the caller provides a
matching exchange, product and intended-use record with active agreement status,
provider verification, timezone-aware unexpired agreement expiry, and evidence
reference. Redistribution is separately denied unless explicitly authorized.

This is a software gate over caller-supplied evidence, not legal advice or
independent verification of an exchange agreement. Evidence must be reviewed
and verified out-of-band. The current implementation returns research-only
and never enables live trading.

## Next implementation gates
1. Confirm current BSE holiday source and each exchange's current calendar
   publication format/version.
2. Obtain subscription contracts and confirm permitted personal research,
   storage, model processing, derived data, retention and redistribution.
3. Obtain official publisher public keys only if the exchanges publish a
   verifiable signing mechanism; otherwise preserve provenance and integrity
   controls without claiming cryptographic publisher authentication.
4. Implement separate authorized download adapters only after endpoint,
   credentials, format, rate limits, entitlement and retention terms are
   documented.
5. Store immutable raw artifacts, retrieval timestamp, source URL, response
   metadata, byte size, SHA-256, license evidence reference and parser lineage.

Research-only. No broker access, credentials, signals, orders or live execution.
