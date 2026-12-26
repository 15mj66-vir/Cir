from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.portfolio_analytics import PriceObservation, analyze_portfolio


def observations(values, *, start=None, step=1):
    first = start or datetime(2026, 1, 1, tzinfo=UTC)
    return [
        PriceObservation(first + timedelta(days=index * step), value)
        for index, value in enumerate(values)
    ]


def sample_prices():
    return {
        "NIFTY": observations([100, 101, 99, 102, 100, 103]),
        "BANK": observations([100, 100.4, 100.1, 100.6, 100.2, 100.7]),
    }


def test_portfolio_returns_covariance_and_correlation_are_consistent():
    result = analyze_portfolio(sample_prices())
    assert result.observations == 5
    assert result.covariance["NIFTY"]["BANK"] == pytest.approx(
        result.covariance["BANK"]["NIFTY"]
    )
    assert result.correlation["NIFTY"]["NIFTY"] == pytest.approx(1.0)
    assert result.converged


def test_analytics_result_retains_dataset_batch_lineage():
    prices = {
        "NIFTY": [
            PriceObservation(item.timestamp, item.close, "batch-nifty")
            for item in observations([100, 101, 99, 102, 100, 103])
        ],
        "BANK": [
            PriceObservation(item.timestamp, item.close, "batch-bank")
            for item in observations([100, 100.4, 100.1, 100.6, 100.2, 100.7])
        ],
    }
    result = analyze_portfolio(prices)
    assert result.dataset_lineage == {
        "BANK": ("batch-bank",),
        "NIFTY": ("batch-nifty",),
    }


def test_minimum_variance_weights_are_long_only_and_sum_to_one():
    result = analyze_portfolio(sample_prices())
    weights = list(result.minimum_variance_weights.values())
    assert all(0 <= value <= 1 for value in weights)
    assert sum(weights) == pytest.approx(1.0)
    assert result.daily_variance >= 0
    assert result.annualized_volatility >= 0


def test_timestamp_intersection_does_not_forward_fill_missing_prices():
    prices = {
        "A": observations([100, 101, 102, 103]),
        "B": observations(
            [100, 102, 103],
            start=datetime(2026, 1, 2, tzinfo=UTC),
        ),
    }
    result = analyze_portfolio(prices)
    assert result.observations == 2


def test_timezone_equivalent_timestamps_align():
    first = datetime(2026, 1, 1, 9, 15, tzinfo=UTC)
    india = datetime.fromisoformat("2026-01-01T14:45:00+05:30")
    prices = {
        "A": observations([100, 101, 99, 102], start=first),
        "B": observations([100, 100.5, 100.2, 100.8], start=india),
    }
    result = analyze_portfolio(prices)
    assert result.observations == 3


def test_duplicate_timestamps_are_rejected():
    stamp = datetime(2026, 1, 1, tzinfo=UTC)
    prices = {
        "A": [
            PriceObservation(stamp, 100),
            PriceObservation(stamp, 101),
            PriceObservation(stamp + timedelta(days=1), 102),
        ],
        "B": observations([100, 101, 102]),
    }
    with pytest.raises(ValueError, match="duplicate price timestamp"):
        analyze_portfolio(prices)


def test_zero_variance_asset_is_rejected():
    prices = {
        "A": observations([100, 100, 100, 100]),
        "B": observations([100, 101, 99, 102]),
    }
    with pytest.raises(ValueError, match="positive finite sample variance"):
        analyze_portfolio(prices)


def test_invalid_optimizer_configuration_is_rejected():
    with pytest.raises(ValueError, match="must be positive"):
        analyze_portfolio(sample_prices(), periods_per_year=0)
