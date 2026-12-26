import random
from pathlib import Path

import pytest

from akhand_arth.contracts import Side
from akhand_arth.portfolio import book as module
from akhand_arth.portfolio.book import (
    BookPosition,
    OptionLeg,
    assess_book,
    guardian_veto,
    option_position,
    plan_hedge,
)


def series(seed: int, n: int = 250, scale: float = 0.01) -> tuple[float, ...]:
    rnd = random.Random(seed)
    return tuple(rnd.gauss(0, scale) for _ in range(n))


INDEX = series(1)


def test_shares_sum_to_one_and_index_part_is_found():
    noise = series(2, scale=0.004)
    a = tuple(1.2 * m + e for m, e in zip(INDEX, noise, strict=True))
    risk = assess_book([BookPosition("A", a, 1e6), BookPosition("NIFTY", INDEX, 5e5)], INDEX)
    assert sum(risk.risk_share.values()) == pytest.approx(1)
    assert max(risk.risk_share, key=risk.risk_share.get) == "A"
    assert 1.6e6 < risk.index_equivalent_inr < 1.8e6
    assert risk.average_correlation > 0.8
    assert 0 < risk.one_in_twenty_loss_inr < risk.worst_loss_inr


def test_opposite_positions_cancel():
    risk = assess_book([BookPosition("L", INDEX, 1e6), BookPosition("S", INDEX, -1e6)], INDEX)
    assert risk.worst_loss_inr == pytest.approx(0, abs=1e-6)


def test_defined_risk_option_cannot_lose_more_than_its_limit():
    crash = (*INDEX[:-1], -0.10)
    legs = [
        OptionLeg("call", Side.BUY, 25000, 65, 0.13, 7 / 365),
        OptionLeg("call", Side.SELL, 25200, 65, 0.13, 7 / 365),
    ]
    spread = option_position("NIFTY", crash, 25000, legs, max_loss_inr=5000)
    single = option_position("NIFTY", crash, 25000, legs[:1])
    assert 0 < spread.delta_inr < single.delta_inr
    assert single.theta_inr < 0 < single.vega_inr
    assert assess_book([spread], crash).worst_loss_inr <= 5000


def test_hedge_is_whole_lots_and_waits_inside_the_band():
    risk = assess_book([BookPosition("A", INDEX, 3.1e6)], INDEX)
    plan = plan_hedge(risk, 1.6e6)
    assert (plan.lots_to_sell, plan.changed) == (2, True)
    assert plan.unseen_volatility_cut > 0.99
    assert plan_hedge(risk, 1.6e6, current_lots_sold=2).changed is False
    small = assess_book([BookPosition("A", INDEX, 5e5)], INDEX)
    assert plan_hedge(small, 1.6e6).lots_to_sell == 0


def test_guardian_refuses_only_what_makes_the_book_worse():
    def risk(*deltas):
        return assess_book([BookPosition(str(i), INDEX, d) for i, d in enumerate(deltas)], INDEX)

    assert guardian_veto(risk(1e6), 2e6) is None
    assert "exceeds" in guardian_veto(risk(3e6), 2e6)
    assert guardian_veto(risk(3e6, -5e5), 2e6, risk(3e6)) is None
    assert guardian_veto(risk(3e6, 5e5), 2e6, risk(3e6))


def test_bad_input_fails_closed():
    good = BookPosition("A", INDEX, 1e6)
    risk = assess_book([good], INDEX)
    calls = [
        lambda: BookPosition("", INDEX, 1),
        lambda: BookPosition("A", INDEX, float("nan")),
        lambda: BookPosition("A", INDEX, 1, max_loss_inr=-1),
        lambda: option_position("A", INDEX, 100, []),
        lambda: assess_book([], INDEX),
        lambda: assess_book([good], INDEX[:30]),
        lambda: assess_book([good], [0.0] * 250),
        lambda: plan_hedge(risk, 0),
        lambda: plan_hedge(risk, 1e6, band=0.3),
        lambda: guardian_veto(risk, 0),
        lambda: guardian_veto(risk, 2e6, limit_fraction=0.05),
    ]
    for call in calls:
        with pytest.raises(ValueError):
            call()


def test_module_has_no_order_path():
    text = Path(module.__file__).read_text(encoding="utf-8")
    assert not any(word in text for word in ("submit_order", "place_order", "PaperBroker", "dhan"))
