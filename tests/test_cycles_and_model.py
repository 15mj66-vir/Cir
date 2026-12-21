import random
from datetime import date, timedelta
from math import exp, pi, sin

import pytest

from akhand_arth.cycles import assess_cycles, calendar_effects, dominant_cycle, variance_ratio
from akhand_arth.direction_model import assess_direction


def path(returns):
    out = [100.0]
    for r in returns:
        out.append(out[-1] * exp(r))
    return out


def noise(seed, n=600, sd=0.01):
    rng = random.Random(seed)
    return [rng.gauss(0, sd) for _ in range(n)]


def test_real_cycle_is_found_and_noise_is_rejected():
    wave = [r + 0.008 * sin(2 * pi * t / 16) for t, r in enumerate(noise(1))]
    period, p = dominant_cycle(wave)
    assert period == pytest.approx(16, abs=0.6) and p < 0.001
    false_alarms = sum(dominant_cycle(noise(s))[1] < 0.05 for s in range(60))
    assert false_alarms <= 8  # about 3 expected
    assert assess_cycles(path(wave)).proven


def test_persistence_direction_and_false_alarm_rate():
    trend, revert, last_t, last_r = [], [], 0.0, 0.0
    for e in noise(2, 1500):
        last_t = 0.3 * last_t + e
        last_r = -0.3 * last_r + e
        trend.append(last_t)
        revert.append(last_r)
    up, down = assess_cycles(path(trend)), assess_cycles(path(revert))
    assert up.persistence == "trending" and up.hurst > 0.5
    assert down.persistence == "mean_reverting" and down.hurst < 0.5
    flagged = sum(assess_cycles(path(noise(s))).persistence != "random" for s in range(100, 140))
    assert flagged <= 6  # about 2 expected


def test_calendar_effect():
    days = [date(2020, 1, 1) + timedelta(days=i) for i in range(1000)]
    base = noise(4, 1000)
    planted = [r + (0.006 if d.weekday() == 0 else 0) for d, r in zip(days, base, strict=True)]
    assert any(e.startswith("Mon") for e in calendar_effects(days, planted))
    assert not calendar_effects(days, base)
    assert assess_cycles(path(planted), [days[0], *days]).calendar_effects


def test_cycle_inputs():
    assert not assess_cycles([100.0] * 300).proven
    assert assess_cycles([100.0, 101.0]).hurst is None
    with pytest.raises(ValueError):
        assess_cycles([1.0, -1.0])
    with pytest.raises(ValueError):
        assess_cycles([1.0, 2.0], [date(2020, 1, 1)])
    with pytest.raises(ValueError):
        variance_ratio([0.1] * 5, 4)
    with pytest.raises(ValueError):
        variance_ratio([0.0] * 20, 2)
    with pytest.raises(ValueError):
        dominant_cycle([0.1] * 5)


def test_model_learns_a_real_pattern_but_not_noise():
    last, momentum = 0.0, []
    for e in noise(5, 900):
        last = 0.6 * last + e
        momentum.append(last)
    good = assess_direction(path(momentum))
    assert good.useful and good.skill > 0.05 and 0 < good.probability_up < 1
    fooled = [assess_direction(path(noise(s, 500)), steps=60) for s in range(20)]
    assert sum(r.useful for r in fooled) <= 3
    assert all(r.probability_up is None for r in fooled if not r.useful)


def test_model_never_uses_later_bars():
    closes = path(noise(6, 500))
    a = assess_direction(closes)
    changed = closes[:-1] + [closes[-1] * 1.3]  # only the last, still unscored step differs
    assert assess_direction(changed).trained_on == a.trained_on
    assert not assess_direction([100.0] * 50).useful
    with pytest.raises(ValueError):
        assess_direction([0.0] * 300)
