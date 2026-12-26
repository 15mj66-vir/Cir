import pytest

from akhand_arth.regime_transitions import confirmed_regime_transitions


def snap(minute, trend="bullish", volatility="normal"):
    return {
        "timestamp": f"2026-12-27T09:{minute:02d}:00+05:30",
        "trend_state": trend,
        "volatility_state": volatility,
    }


def test_initial_regime_requires_consecutive_confirmations():
    events = confirmed_regime_transitions([snap(0), snap(1)], confirmations=2)
    assert len(events) == 1
    assert events[0]["event_type"] == "initial_regime"
    assert events[0]["effective_at"].endswith("09:00:00+05:30")
    assert events[0]["confirmed_at"].endswith("09:01:00+05:30")


def test_transition_requires_consecutive_matching_snapshots():
    events = confirmed_regime_transitions(
        [snap(0), snap(1), snap(2, "bearish"), snap(3), snap(4, "bearish"), snap(5, "bearish")],
        confirmations=2,
    )
    assert len(events) == 2
    assert events[1]["event_type"] == "transition"
    assert events[1]["previous_trend_state"] == "bullish"
    assert events[1]["trend_state"] == "bearish"


def test_unknown_snapshot_breaks_pending_candidate():
    events = confirmed_regime_transitions(
        [
            snap(0),
            snap(1),
            snap(2, "bearish"),
            snap(3, "unknown"),
            snap(4, "bearish"),
            snap(5, "bearish"),
        ],
        confirmations=2,
    )
    assert len(events) == 2
    assert events[1]["effective_at"].endswith("09:04:00+05:30")


def test_volatility_axis_transition_is_independent():
    events = confirmed_regime_transitions(
        [snap(0), snap(1), snap(2, volatility="high"), snap(3, volatility="high")],
        confirmations=2,
    )
    assert events[1]["trend_state"] == "bullish"
    assert events[1]["volatility_state"] == "high"


def test_repeated_confirmed_state_does_not_emit_duplicate_events():
    events = confirmed_regime_transitions([snap(i) for i in range(5)], confirmations=2)
    assert len(events) == 1


@pytest.mark.parametrize("confirmations", [0, -1, True, 1.5])
def test_invalid_confirmation_count(confirmations):
    with pytest.raises(ValueError):
        confirmed_regime_transitions([], confirmations=confirmations)


def test_rejects_naive_timestamp():
    item = snap(0)
    item["timestamp"] = "2026-12-27T09:00:00"
    with pytest.raises(ValueError, match="timezone"):
        confirmed_regime_transitions([item])


def test_rejects_non_increasing_timestamps():
    with pytest.raises(ValueError, match="strictly increasing"):
        confirmed_regime_transitions([snap(1), snap(1)])


def test_rejects_invalid_state():
    item = snap(0)
    item["trend_state"] = "maybe"
    with pytest.raises(ValueError, match="invalid regime"):
        confirmed_regime_transitions([item])


def test_rejects_non_mapping_snapshot():
    with pytest.raises(ValueError, match="mapping"):
        confirmed_regime_transitions([None])


def test_rejects_invalid_timestamp():
    item = snap(0)
    item["timestamp"] = "not-a-time"
    with pytest.raises(ValueError, match="invalid"):
        confirmed_regime_transitions([item])
