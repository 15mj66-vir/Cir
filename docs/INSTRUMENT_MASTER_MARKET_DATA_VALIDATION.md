# Instrument Master and Market Data Validation

This increment adds a normalized CSV importer for instrument metadata and a fail-closed quote validator.

## Import contract

The importer expects normalized columns: instrument_id, exchange, segment, symbol, currency, lot_size, contract_multiplier, tick_size, effective_from, verified_at and source. Duplicate IDs, missing columns, invalid values and naive verification timestamps are rejected. Native exchange files require a separately maintained mapping/normalization adapter; this importer does not scrape or claim direct NSE/BSE/MCX connectivity.

Order validation checks known/effective instrument, positive lot count, positive finite limit price and tick-size alignment. Expiry metadata is not yet modeled; it must be added to a source-specific derivatives contract schema before expiry-sensitive routing.

## Quote validation

Quotes require instrument identity, exchange/symbol, bid/ask/last, observation and receive timestamps, source and optional sequence. The validator checks freshness, future skew, timestamp order, identity, positive finite prices, non-crossed book and last-price tick alignment. A valid quote object is not a guarantee that the source is authoritative or that the order book is complete; the adapter must authenticate and provenance-tag its feed.

Missing, stale, future-dated, mismatched or invalid quotes must block downstream proposal creation. No live broker or exchange API is connected by this module.
