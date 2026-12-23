from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.options_portfolio import (
    OptionPosition,
    aggregate_portfolio_greeks,
    portfolio_scenario_pnl,
)

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)


def position(
    instrument_id="NIFTY-C-25000",
    quantity=1,
    source="Dhan",
    as_of=NOW,
    kind="call",
):
    return OptionPosition(
        instrument_id=instrument_id,
        kind=kind,
        spot=25000,
        strike=25000,
        time_years=30 / 365,
        rate=0.06,
        volatility=0.18,
        signed_quantity=quantity,
        multiplier=25,
        market_data_source=source,
        market_data_as_of=as_of,
    )


def test_aggregates_signed_and_gross_greeks_across_legs():
    report = aggregate_portfolio_greeks(
        [position(quantity=2), position("NIFTY-C-25100", quantity=-1)],
        NOW,
    )
    assert len(report.positions) == 2
    assert report.net_exposure["delta"] != 0
    assert report.gross_exposure["delta"] >= abs(report.net_exposure["delta"])
    assert report.market_data_sources == ("Dhan",)


def test_equal_long_and_short_positions_net_to_zero_but_gross_remains():
    report = aggregate_portfolio_greeks(
        [position(quantity=1), position("NIFTY-C-25000-B", quantity=-1)],
        NOW,
    )
    assert report.net_exposure["delta"] == pytest.approx(0)
    assert report.gross_exposure["delta"] > 0


@pytest.mark.parametrize("bad_timestamp", [NOW - timedelta(seconds=31), NOW + timedelta(seconds=1)])
def test_stale_or_future_market_data_fails_closed(bad_timestamp):
    with pytest.raises(ValueError):
        aggregate_portfolio_greeks([position(as_of=bad_timestamp)], NOW)


def test_missing_provenance_and_naive_timestamp_rejected():
    with pytest.raises(ValueError, match="market_data_source"):
        position(source=" ")
    with pytest.raises(ValueError, match="timezone-aware"):
        position(as_of=datetime(2026, 12, 20, 12, 0))


def test_invalid_report_clock_and_empty_positions_rejected():
    with pytest.raises(ValueError):
        aggregate_portfolio_greeks([], NOW)
    with pytest.raises(ValueError):
        aggregate_portfolio_greeks([position()], datetime(2026, 12, 20))


def test_scenario_full_repricing_long_call_up_move_and_vol_up():
    pos = position()
    pnl = portfolio_scenario_pnl([pos], 0.02, 0.03)
    assert pnl > 0


def test_scenario_rejects_invalid_shock():
    with pytest.raises(ValueError):
        portfolio_scenario_pnl([position()], -1.0, 0.0)
    with pytest.raises(ValueError):
        portfolio_scenario_pnl([position()], 0.0, 0.0, elapsed_days=31)
