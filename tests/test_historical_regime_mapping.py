from __future__ import annotations

from copy import deepcopy

import pytest

from akhand_arth.historical_regime_mapping import build_historical_regime_map


DATA_HASH = "a" * 64


def make_bars(count: int = 26) -> list[dict[str, object]]:
    bars = []
    for index in range(count):
        close = 100.0 + index
        bars.append(
            {
                "timestamp": f"2026-01-01T09:{index:02d}:00+05:30",
                "is_complete": True,
                "high": close + 1.0,
                "low": close - 1.0,
                "close": close,
            }
        )
    return bars


def build(bars: list[dict[str, object]]) -> dict[str, object]:
    return build_historical_regime_map(
        bars,
        instrument_id="NSE:TEST",
        timeframe="5m",
        session_id="NSE-2026-01-01",
        source_data_sha256=DATA_HASH,
        lookback=5,
        min_observations=5,
        confirmations=2,
        high_volatility_threshold=0.5,
        low_volatility_threshold=0.001,
    )


def test_builds_point_in_time_snapshots_and_transitions() -> None:
    result = build(make_bars())
    assert result["snapshot_count"] == 21
    assert result["classified_snapshot_count"] == 21
    assert result["transition_count"] >= 1
    first = result["snapshots"][0]
    assert first["timestamp"] == "2026-01-01T09:05:00+05:30"
    assert first["source_data_sha256"] == DATA_HASH
    assert result["persistence_status"] == "not_persisted"
    assert result["research_only"] is True


def test_mapping_id_is_deterministic_for_same_inputs() -> None:
    bars = make_bars()
    assert build(bars)["mapping_id"] == build(deepcopy(bars))["mapping_id"]


def test_mapping_id_changes_when_source_hash_changes() -> None:
    bars = make_bars()
    first = build(bars)
    second = build_historical_regime_map(
        bars,
        instrument_id="NSE:TEST",
        timeframe="5m",
        session_id="NSE-2026-01-01",
        source_data_sha256="b" * 64,
        lookback=5,
        min_observations=5,
        confirmations=2,
        high_volatility_threshold=0.5,
        low_volatility_threshold=0.001,
    )
    assert first["mapping_id"] != second["mapping_id"]


@pytest.mark.parametrize(
    "mutator, message",
    [
        (lambda bars: bars[0].update(is_complete=False), "is_complete=True"),
        (lambda bars: bars[1].update(timestamp=bars[0]["timestamp"]), "strictly increasing"),
        (lambda bars: bars[0].update(timestamp="2026-01-01T09:00:00"), "include a timezone"),
    ],
)
def test_rejects_untrusted_bar_order_or_completion(
    mutator: object, message: str
) -> None:
    bars = make_bars()
    mutator(bars)  # type: ignore[operator]
    with pytest.raises(ValueError, match=message):
        build(bars)


def test_rejects_invalid_data_hash() -> None:
    with pytest.raises(ValueError, match="64-character"):
        build_historical_regime_map(
            make_bars(),
            instrument_id="NSE:TEST",
            timeframe="5m",
            session_id="NSE-2026-01-01",
            source_data_sha256="not-a-hash",
            lookback=5,
        )


def test_rejects_insufficient_history() -> None:
    with pytest.raises(ValueError, match="not enough bars"):
        build(make_bars(5))


def test_future_bars_do_not_change_earlier_snapshot() -> None:
    bars = make_bars()
    original = build(bars)
    changed = deepcopy(bars)
    changed[-1]["close"] = 500.0
    changed[-1]["high"] = 501.0
    changed[-1]["low"] = 499.0
    revised = build(changed)
    assert original["snapshots"][-2] == revised["snapshots"][-2]
