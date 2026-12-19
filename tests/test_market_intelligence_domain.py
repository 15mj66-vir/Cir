from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.bars import Bar
from akhand_arth.contracts import Stance
from akhand_arth.market_data import Venue
from akhand_arth.market_intelligence_domain import (
    MarketBreadth,
    MarketIntelligenceRequest,
    SectorRelativeStrength,
    assess_market,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def bars(*, start=NOW - timedelta(minutes=20), direction=1):
    result = []
    for index in range(21):
        close = 100 + direction * index
        result.append(
            Bar(
                time=start + timedelta(minutes=index),
                open=close - 0.2 * direction,
                high=close + 0.5,
                low=close - 0.5,
                close=close,
                volume=1000 + index,
            )
        )
    return result


def request(**changes):
    payload = {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": Venue.NSE,
        "timeframe": "1m",
        "observed_at": NOW,
        "bars": bars(),
        "breadth": {"advancers": 120, "decliners": 30, "unchanged": 10},
        "sector_relative_strength": [
            {"sector": "IT", "return_pct": 1.8},
            {"sector": "Bank", "return_pct": -0.4},
            {"sector": "Auto", "return_pct": 2.1},
        ],
        "benchmark_return_pct": 0.7,
    }
    return MarketIntelligenceRequest(**(payload | changes))


def test_market_intelligence_assesses_uptrend_and_breadth():
    result = assess_market(request(), now=NOW)
    assert result.regime == "trend_up"
    assert result.stance is Stance.BULLISH
    assert result.breadth_net_ratio == pytest.approx(0.5625)
    assert result.leading_sectors == ["Auto", "IT", "Bank"]
    assert result.advisory_only is True
    assert result.confidence > 0


def test_market_intelligence_assesses_downtrend():
    result = assess_market(request(bars=bars(direction=-1)), now=NOW)
    assert result.regime == "trend_down"
    assert result.stance is Stance.BEARISH


def test_market_intelligence_rejects_non_monotonic_bar_times():
    values = bars()
    values[10] = values[9]
    with pytest.raises(ValidationError, match="strictly increasing"):
        request(bars=values)


def test_market_intelligence_rejects_bar_after_observation_time():
    with pytest.raises(ValidationError, match="later than observed_at"):
        request(bars=bars(start=NOW - timedelta(minutes=19)))


def test_market_intelligence_rejects_naive_observation_time():
    with pytest.raises(ValidationError, match="timezone-aware"):
        request(observed_at=datetime(2026, 12, 20, 10, 0))


def test_market_intelligence_rejects_too_few_bars():
    with pytest.raises(ValidationError):
        request(bars=bars()[:20])


def test_market_intelligence_stale_data_abstains():
    old = NOW - timedelta(hours=1)
    result = assess_market(
        request(
            observed_at=NOW,
            bars=bars(start=old - timedelta(minutes=20)),
        ),
        now=NOW,
    )
    assert result.stance is Stance.ABSTAIN
    assert result.confidence == 0
    assert "stale bar data" in result.warnings


def test_market_intelligence_flags_event_risk_without_claiming_direction_is_safe():
    result = assess_market(request(event_risk=True), now=NOW)
    assert result.event_risk is True
    assert "elevated event risk requires scenario review" in result.warnings
    assert result.confidence < 1


def test_market_breadth_zero_snapshot_is_explicitly_warned():
    result = assess_market(
        request(breadth=MarketBreadth(advancers=0, decliners=0, unchanged=0)),
        now=NOW,
    )
    assert "breadth snapshot has zero constituents" in result.warnings


def test_market_intelligence_rejects_unknown_fields():
    payload = request().model_dump()
    payload["broker_order"] = {"side": "buy"}
    with pytest.raises(ValidationError):
        MarketIntelligenceRequest.model_validate(payload)


def test_market_intelligence_validates_sector_relative_strength_bounds():
    with pytest.raises(ValidationError):
        SectorRelativeStrength(sector="IT", return_pct=101)
