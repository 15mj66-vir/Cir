from datetime import UTC, datetime, timedelta

import pytest
from pydantic import ValidationError

from akhand_arth.bars import Bar
from akhand_arth.contracts import Stance
from akhand_arth.market_data import Venue
from akhand_arth.technical_analysis_domain import (
    TechnicalAnalysisRequest,
    assess_technical,
)

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def make_bars(*, direction=1, breakout=False, start=None, volume=1000):
    start = start or NOW - timedelta(minutes=50)
    result = []
    for index in range(51):
        close = 100 + direction * index
        if breakout and index == 50:
            close = 160 if direction > 0 else 40
        result.append(
            Bar(
                time=start + timedelta(minutes=index),
                open=close - 0.2 * direction,
                high=close + 0.5,
                low=close - 0.5,
                close=close,
                volume=volume * (2.5 if breakout and index == 50 else 1),
            )
        )
    return result


def request(**changes):
    values = {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": Venue.NSE,
        "timeframe": "1m",
        "observed_at": NOW,
        "bars": make_bars(),
    }
    return TechnicalAnalysisRequest(**(values | changes))


def test_technical_assessment_calculates_moving_averages_atr_and_efficiency():
    result = assess_technical(request(), now=NOW)
    assert result.sma20 > 0
    assert result.sma50 > 0
    assert result.atr14 > 0
    assert result.efficiency_ratio20 == pytest.approx(1.0)
    assert result.regime == "trend_up"
    assert result.stance is Stance.BULLISH
    assert result.advisory_only is True


def test_breakout_requires_volume_confirmation_to_receive_confirmed_label():
    result = assess_technical(
        request(bars=make_bars(breakout=True, volume=1000)),
        now=NOW,
    )
    assert result.breakout_candidate == "up"
    assert result.volume_confirmed is True
    assert result.setup_label == "breakout_up_volume_confirmed"


def test_breakout_without_volume_confirmation_is_labelled_unconfirmed():
    bars = make_bars(breakout=True, volume=1000)
    bars[-1] = bars[-1].model_copy(update={"volume": 1000})
    result = assess_technical(request(bars=bars), now=NOW)
    assert result.breakout_candidate == "up"
    assert result.volume_confirmed is False
    assert result.setup_label == "breakout_up_unconfirmed"


def test_downside_breakout_is_detected():
    result = assess_technical(
        request(bars=make_bars(direction=-1, breakout=True)),
        now=NOW,
    )
    assert result.breakout_candidate == "down"
    assert result.setup_label == "breakout_down_volume_confirmed"


def test_stale_technical_data_forces_abstention():
    old = NOW - timedelta(hours=1)
    result = assess_technical(
        request(bars=make_bars(start=old - timedelta(minutes=50))),
        now=NOW,
    )
    assert result.stance is Stance.ABSTAIN
    assert "stale bar data" in result.warnings


def test_technical_request_rejects_non_monotonic_and_future_bars():
    bars = make_bars()
    bars[20] = bars[19]
    with pytest.raises(ValidationError, match="strictly increasing"):
        request(bars=bars)
    with pytest.raises(ValidationError, match="later than observed_at"):
        request(bars=make_bars(start=NOW - timedelta(minutes=49)))


def test_technical_request_requires_51_bars_and_timezone_aware_observation():
    with pytest.raises(ValidationError):
        request(bars=make_bars()[:50])
    with pytest.raises(ValidationError, match="timezone-aware"):
        request(observed_at=datetime(2026, 12, 20, 10, 0))


def test_technical_assessment_rejects_invalid_volume_multiple():
    with pytest.raises(ValidationError):
        request(volume_multiple=0.5)
