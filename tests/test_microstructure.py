from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.market_data import DepthLevel, DepthSnapshot, EventMetadata, Venue
from akhand_arth.microstructure import compute_features

NOW = datetime(2026, 12, 31, 9, 15, tzinfo=UTC)


def book(sequence: int, seconds: int = 0) -> DepthSnapshot:
    event_time = NOW + timedelta(seconds=seconds)
    return DepthSnapshot(
        metadata=EventMetadata(
            instrument_id="NIFTY",
            venue=Venue.SIMULATED,
            source_id="synthetic",
            sequence_id=sequence,
            event_time=event_time,
            received_at=event_time + timedelta(milliseconds=1),
            provenance="synthetic",
        ),
        bids=[DepthLevel(price=100, quantity=10), DepthLevel(price=99, quantity=5)],
        asks=[DepthLevel(price=101, quantity=12), DepthLevel(price=102, quantity=4)],
    )


def test_compute_features_accepts_positive_depth_and_returns_finite_imbalance():
    result = compute_features([book(1)], [], depth=1)
    assert result.depth_imbalance == pytest.approx((10 - 12) / (10 + 12))


@pytest.mark.parametrize("depth", [0, -1, True, 1.5, "2", None])
def test_compute_features_rejects_invalid_depth(depth):
    with pytest.raises(ValueError, match="depth must be a positive integer"):
        compute_features([book(1)], [], depth=depth)


@pytest.mark.parametrize("ratio", [-0.1, 1.1, float("nan"), float("inf"), True])
def test_compute_features_rejects_invalid_absorption_ratio(ratio):
    with pytest.raises(ValueError, match="absorption_ratio"):
        compute_features([book(1)], [], absorption_ratio=ratio)


@pytest.mark.parametrize("move", [-0.1, float("nan"), float("inf"), True])
def test_compute_features_rejects_invalid_absorption_move(move):
    with pytest.raises(ValueError, match="absorption_move_bps"):
        compute_features([book(1)], [], absorption_move_bps=move)
