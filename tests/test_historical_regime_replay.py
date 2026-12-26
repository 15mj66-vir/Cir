from __future__ import annotations

import sqlite3

from akhand_arth.historical_regime_mapping import build_historical_regime_map
from akhand_arth.historical_regime_store import HistoricalRegimeStore
from akhand_arth.historical_regime_replay import verify_historical_regime_replay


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


def make_store_and_mapping() -> tuple[HistoricalRegimeStore, dict[str, object]]:
    bars = make_bars()
    mapping = build_historical_regime_map(
        bars,
        instrument_id="NSE:TEST",
        timeframe="5m",
        session_id="NSE-2026-01-01",
        source_data_sha256="a" * 64,
        lookback=5,
        min_observations=5,
        confirmations=2,
        high_volatility_threshold=0.5,
        low_volatility_threshold=0.001,
    )
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    store.save(mapping)
    return store, mapping


def test_identical_input_replay_is_verified() -> None:
    store, mapping = make_store_and_mapping()
    result = verify_historical_regime_replay(
        make_bars(), mapping_id=mapping["mapping_id"], store=store
    )
    assert result["status"] == "verified"
    assert result["matched"] is True
    assert result["replay_id"]


def test_changed_historical_bar_fails_exact_replay() -> None:
    store, mapping = make_store_and_mapping()
    bars = make_bars()
    bars[-1]["close"] = 400.0
    bars[-1]["high"] = 401.0
    bars[-1]["low"] = 399.0
    result = verify_historical_regime_replay(
        bars, mapping_id=mapping["mapping_id"], store=store
    )
    assert result["status"] == "mismatch"
    assert result["matched"] is False


def test_missing_mapping_is_reported_without_rebuild() -> None:
    store = HistoricalRegimeStore(sqlite3.connect(":memory:"))
    result = verify_historical_regime_replay(
        make_bars(), mapping_id="c" * 64, store=store
    )
    assert result["status"] == "missing"
    assert result["reason"] == "mapping_not_found"
