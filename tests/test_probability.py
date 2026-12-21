import random
from math import comb

import pytest

from akhand_arth import probability as p


def test_wilson_matches_published_value_and_shrinks():
    low, high = p.win_rate_interval(5, 10)
    assert (low, high) == (pytest.approx(0.2366, abs=1e-3), pytest.approx(0.7634, abs=1e-3))
    wide = high - low
    low, high = p.win_rate_interval(500, 1000)
    assert high - low < wide / 5
    with pytest.raises(ValueError):
        p.win_rate_interval(3, 2)


def test_bayes_equals_exact_binomial_sum():
    exact = sum(comb(11, j) * 0.5**11 for j in range(8))
    assert p.probability_win_rate_above(7, 10, 0.5) == pytest.approx(exact)
    assert p.probability_win_rate_above(0, 1, 0.5) == pytest.approx(0.25)
    with pytest.raises(ValueError):
        p.probability_win_rate_above(1, 2, 1)


def test_breakeven():
    assert p.breakeven_win_rate(2, 1) == pytest.approx(1 / 3)
    with pytest.raises(ValueError):
        p.breakeven_win_rate(0, 1)


def test_interval_and_p_value_separate_edge_from_noise():
    rng = random.Random(1)
    edge = [rng.gauss(0.5, 1) for _ in range(200)]
    noise = [rng.gauss(0, 1) for _ in range(200)]
    assert p.mean_interval(edge)[0] > 0 and p.edge_p_value(edge) < 0.001
    low, high = p.mean_interval(noise)
    assert low < 0 < high
    assert p.mean_interval(edge) == p.mean_interval(edge)
    assert p.edge_p_value([1, 1]) == 0 and p.edge_p_value([-1, -1]) == 1
    with pytest.raises(ValueError):
        p.edge_p_value([1, float("nan")])


def test_holm():
    assert p.holm_adjust([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    with pytest.raises(ValueError):
        p.holm_adjust([2])


def test_conditional_probability():
    out = p.conditional_probability([True, False, True, False], [True, True, False, False])
    assert out["probability"] == 0.5 and out["samples"] == 2 and out["base_rate"] == 0.5
    assert p.conditional_probability([True], [False])["probability"] is None
    with pytest.raises(ValueError):
        p.conditional_probability([], [])


def test_touch_probability_against_simulation():
    from math import exp, sqrt

    rng, hits, n, steps = random.Random(3), 0, 4000, 400
    vol, years = 0.2, 0.25
    dt = years / steps
    for _ in range(n):
        s = 100.0
        for _ in range(steps):
            s *= exp(-vol * vol / 2 * dt + vol * sqrt(dt) * rng.gauss(0, 1))
            if s >= 108:
                hits += 1
                break
    model = p.touch_probability(100, 108, years, vol)
    # A simulation in steps misses some touches, so the model must sit a little above it.
    assert 0 <= model - hits / n < 0.035
    assert model > p.finish_above_probability(100, 108, years, vol)
    assert p.touch_probability(100, 100, 1, 0.2) == 1
    assert p.touch_probability(100, 95, 1, 0.2) > p.touch_probability(100, 80, 1, 0.2)
    for f in (p.touch_probability, p.finish_above_probability):
        with pytest.raises(ValueError):
            f(100, 0, 1, 0.2)


def test_brier():
    assert p.brier_score([1, 0], [True, False]) == {"brier": 0, "reference": 0.25, "skill": 1}
    assert p.brier_score([0.5, 0.5], [True, False])["skill"] == 0
    assert p.brier_score([0.9], [True])["skill"] == 0
    for bad in (([], []), ([2], [True])):
        with pytest.raises(ValueError):
            p.brier_score(*bad)


def test_tail_loss_and_drawdown():
    var, shortfall = p.tail_loss([-float(i) for i in range(1, 101)])
    assert var == 96 and shortfall == 98
    with pytest.raises(ValueError):
        p.tail_loss([1.0] * 20, 0.1)
    assert p.drawdown_risk([-1.0] * 10, 5)["probability"] == 1
    assert p.drawdown_risk([1.0] * 10, 5) == {
        "probability": 0, "median_drawdown_r": 0, "p95_drawdown_r": 0
    }
    with pytest.raises(ValueError):
        p.drawdown_risk([1.0] * 10, 0)
