# India Market Contract Metadata and Cost Estimator

This module adds strict instrument metadata and a parameterized round-trip charge estimator for paper research.

## Instrument master inputs

Exchange, segment, symbol, currency, lot size, contract multiplier, tick size, effective date, source and timezone-aware verification timestamp are mandatory. Unsupported exchanges/segments and non-positive lot/multiplier/tick values are rejected.

## Charge model

The caller must provide rates and their source/effective date/verification timestamp. The estimator separately calculates brokerage (with per-order cap), exchange transaction charges, SEBI turnover charges, sell-side STT, buy-side stamp duty, GST on brokerage + exchange + SEBI charges, and two-sided slippage in basis points. All rates are decimal fractions, not percentages (e.g. 0.0002 = 0.02%). The formula is deliberately parameterized: it does not embed current statutory rates or a broker's tariff.

## Safety boundaries

This is an estimate, not a contract note or tax/legal interpretation. Real rates differ by exchange, segment, product, delivery/intraday treatment, order and broker plan. Some taxes/fees may have minimums, caps, rounding rules or exemptions not represented here. Instrument multiplier semantics must be confirmed by the authoritative instrument master; lot size and multiplier are separate inputs. Validate the calculator against current exchange/broker schedules and actual contract notes before using it for sizing. No live broker integration is included.
