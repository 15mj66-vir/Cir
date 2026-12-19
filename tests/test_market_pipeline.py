from datetime import UTC, datetime, timedelta

from akhand_arth.bars import Bar
from akhand_arth.contracts import RiskRequest
from akhand_arth.feeds import FeedRouter
from akhand_arth.indicators import Regime
from akhand_arth.market_data import DepthLevel, DepthSnapshot, EventMetadata, Venue
from akhand_arth.market_pipeline import evaluate_market_pipeline


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
VENUES = frozenset({Venue.NSE})


class MemoryFeed:
    source_id = "licensed-test-feed"
    venues = VENUES

    def __init__(self, events):
        self.items = events

    def events(self, instrument_id, since):
        return iter(self.items)


def book(sequence, *, at=None, instrument="ABC", venue=Venue.NSE, source="licensed-test-feed"):
    at = at or NOW - timedelta(milliseconds=300 - sequence * 100)
    metadata = EventMetadata(
        instrument_id=instrument,
        venue=venue,
        source_id=source,
        sequence_id=sequence,
        event_time=at,
        received_at=at,
        provenance="exchange",
        entitled=True,
    )
    mid = 100 + sequence * 0.05
    return DepthSnapshot(
        metadata=metadata,
        bids=[DepthLevel(price=mid - 0.05, quantity=100 + sequence)],
        asks=[DepthLevel(price=mid + 0.05, quantity=90)],
    )


def trend_bars():
    return [
        Bar(
            time=NOW - timedelta(days=25 - i),
            open=100 + i,
            high=101 + i,
            low=99 + i,
            close=100.5 + i,
            volume=1000,
        )
        for i in range(25)
    ]


def risk_request():
    return RiskRequest(
        capital=2_000_000,
        entry_price=101,
        stop_price=100,
        estimated_round_trip_cost=100,
    )


def run(events):
    feed = MemoryFeed(events)
    router = FeedRouter({Venue.NSE: feed}, max_age=timedelta(seconds=5))
    return evaluate_market_pipeline(
        router,
        venue=Venue.NSE,
        instrument_id="ABC",
        since=NOW - timedelta(seconds=5),
        now=NOW,
        bars=trend_bars(),
        risk_request=risk_request(),
    )


def test_clean_market_window_reaches_advisory_risk_gate():
    result = run([book(0), book(1), book(2)])
    assert result.data_eligible
    assert result.risk_ready
    assert result.flow is not None
    assert result.regime is Regime.UP
    assert result.risk is not None and result.risk.allowed
    assert result.risk.estimated_loss <= 10_000


def test_stale_market_window_short_circuits_before_risk():
    stale = NOW - timedelta(seconds=30)
    result = run([book(0, at=stale), book(1, at=stale), book(2, at=stale)])
    assert not result.data_eligible
    assert result.risk is None
    assert any("stale" in reason for reason in result.quality_reasons)


def test_sequence_gap_short_circuits_before_risk():
    result = run([book(0), book(1), book(3)])
    assert not result.data_eligible
    assert result.risk is None
    assert "sequence gap" in result.quality_reasons


def test_wrong_instrument_short_circuits_before_risk():
    result = run([book(0, instrument="OTHER"), book(1), book(2)])
    assert not result.data_eligible
    assert result.risk is None
    assert any("instrument" in reason for reason in result.quality_reasons)


def test_insufficient_depth_does_not_reach_risk():
    result = run([book(0)])
    assert result.data_eligible
    assert not result.risk_ready
    assert result.risk is None


def test_unknown_regime_does_not_reach_risk():
    feed = MemoryFeed([book(0), book(1), book(2)])
    router = FeedRouter({Venue.NSE: feed}, max_age=timedelta(seconds=5))
    result = evaluate_market_pipeline(
        router,
        venue=Venue.NSE,
        instrument_id="ABC",
        since=NOW - timedelta(seconds=5),
        now=NOW,
        bars=[],
        risk_request=risk_request(),
    )
    assert result.data_eligible
    assert result.regime is Regime.UNKNOWN
    assert result.risk is None
