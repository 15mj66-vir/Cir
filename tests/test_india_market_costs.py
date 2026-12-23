from datetime import UTC, date, datetime, timedelta

import pytest

from akhand_arth.india_market_costs import (
    IndiaChargeRates,
    InstrumentSpec,
    MarketContractError,
    estimate_india_trade_costs,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def instrument(**overrides):
    values = dict(
        instrument_id="NSE:NIFTY-FUT-2026-12",
        exchange="NSE",
        segment="EQUITY_FUTURES",
        symbol="NIFTY-DEC-FUT",
        currency="INR",
        lot_size=25,
        contract_multiplier=1.0,
        tick_size=0.05,
        effective_from=date(2026, 1, 1),
        source="validated-test-master",
        verified_at=NOW,
    )
    values.update(overrides)
    return InstrumentSpec(**values)


def rates(**overrides):
    values = dict(
        brokerage_rate=0.0003,
        brokerage_cap_per_order=20.0,
        exchange_transaction_rate=0.00002,
        sebi_turnover_rate=0.000001,
        stt_sell_rate=0.0002,
        stamp_buy_rate=0.00003,
        gst_rate=0.18,
        slippage_bps_per_side=2.0,
        source="test-rate-sheet",
        effective_from=date(2026, 1, 1),
        verified_at=NOW,
    )
    values.update(overrides)
    return IndiaChargeRates(**values)


def test_parameterized_round_trip_cost_breakdown_and_caps():
    result = estimate_india_trade_costs(
        instrument(),
        rates(),
        quantity_lots=2,
        entry_price=25000,
        exit_price=25100,
        exit_side="sell",
        as_of=NOW,
    )
    assert result.buy_turnover == pytest.approx(1_250_000)
    assert result.sell_turnover == pytest.approx(1_255_000)
    assert result.brokerage == pytest.approx(40)
    assert result.stt > 0 and result.stamp_duty > 0 and result.gst > 0
    assert result.total_estimated_cost == pytest.approx(
        result.brokerage
        + result.exchange_transaction
        + result.sebi_turnover
        + result.stt
        + result.stamp_duty
        + result.gst
        + result.slippage
    )
    assert result.currency == "INR"


def test_sell_exit_side_and_freshness_are_explicit():
    result = estimate_india_trade_costs(
        instrument(),
        rates(),
        quantity_lots=1,
        entry_price=25000,
        exit_price=24900,
        exit_side="buy",
        as_of=NOW,
    )
    assert result.sell_turnover == pytest.approx(625000)
    with pytest.raises(MarketContractError, match="stale"):
        estimate_india_trade_costs(
            instrument(),
            rates(verified_at=NOW - timedelta(days=45)),
            quantity_lots=1,
            entry_price=25000,
            exit_price=24900,
            exit_side="buy",
            as_of=NOW,
        )


def test_rejects_invalid_instrument_metadata_and_rates():
    with pytest.raises(MarketContractError, match="lot_size"):
        instrument(lot_size=0)
    with pytest.raises(MarketContractError, match="tick_size"):
        instrument(tick_size=0)
    with pytest.raises(MarketContractError, match="non-negative"):
        rates(stt_sell_rate=-0.1)
    with pytest.raises(MarketContractError, match="timezone"):
        instrument(verified_at=datetime(2026, 12, 20, 12, 0))


def test_rejects_invalid_trade_quantity_side_and_price():
    with pytest.raises(MarketContractError, match="quantity_lots"):
        estimate_india_trade_costs(
            instrument(),
            rates(),
            quantity_lots=0,
            entry_price=100,
            exit_price=101,
            exit_side="sell",
            as_of=NOW,
        )
    with pytest.raises(MarketContractError, match="exit_side"):
        estimate_india_trade_costs(
            instrument(),
            rates(),
            quantity_lots=1,
            entry_price=100,
            exit_price=101,
            exit_side="hold",
            as_of=NOW,
        )
    with pytest.raises(MarketContractError, match="prices"):
        estimate_india_trade_costs(
            instrument(),
            rates(),
            quantity_lots=1,
            entry_price=float("nan"),
            exit_price=101,
            exit_side="sell",
            as_of=NOW,
        )
