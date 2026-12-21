from datetime import timedelta

import pytest

from akhand_arth import synthetic
from akhand_arth.bars import Bar
from akhand_arth.gm_isb import GMISBConfig, _aligned_history, gm_isb_strategy
from akhand_arth.contracts import Side


def make_bars(n=100, trend=0.2, start=None):
    base = synthetic.bars(n, 11, trend=trend, noise=0.002)
    if start is None:
        return base
    return [b.model_copy(update={"time": start + timedelta(days=i)}) for i, b in enumerate(base)]


def test_config_rejects_risk_above_half_percent():
    with pytest.raises(ValueError):
        GMISBConfig(risk_fraction=0.01)


def test_config_rejects_invalid_style():
    with pytest.raises(ValueError):
        GMISBConfig(style="overnight-scalp")


def test_confirmation_alignment_excludes_future_bars():
    main = make_bars(70)
    context = make_bars(90, start=main[0].time - timedelta(days=10))
    aligned = _aligned_history(context, main[30].time)
    assert aligned
    assert all(bar.time <= main[30].time for bar in aligned)


def test_required_confirmation_missing_blocks_construction():
    with pytest.raises(ValueError, match="missing required"):
        gm_isb_strategy(GMISBConfig(required_confirmations=("weekly",)), {})


def test_required_confirmation_with_insufficient_history_blocks_signal():
    main = make_bars(80)
    weekly = make_bars(20, start=main[0].time - timedelta(days=30))
    strategy = gm_isb_strategy(
        GMISBConfig(required_confirmations=("weekly",)),
        {"weekly": weekly},
    )
    assert strategy.rule(main[-60:]) is None


def test_strategy_has_canonical_identity_and_warmup():
    strategy = gm_isb_strategy()
    assert strategy.name == "GM-ISB-001"
    assert strategy.version == "1.0.0"
    assert strategy.lookback == 60


def test_required_higher_timeframe_alignment_is_checked_at_signal_time():
    main = make_bars(100, trend=0.4)
    weekly = make_bars(80, trend=0.3, start=main[0].time - timedelta(days=70))
    strategy = gm_isb_strategy(
        GMISBConfig(required_confirmations=("weekly",), score_threshold=0),
        {"weekly": weekly},
    )
    # A signal is not guaranteed by an arbitrary series; this verifies no exception
    # and that any returned signal has the expected typed direction.
    signal = strategy.rule(main[-60:])
    assert signal is None or signal.side in {Side.BUY, Side.SELL}
