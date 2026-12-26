import pytest

from akhand_arth.contracts import Side
from akhand_arth.options import Leg
from akhand_arth.options_toolkit import (
    BasketIn,
    ChainIn,
    ChainRow,
    SuggestIn,
    WhatIfIn,
    basket_preview,
    buildup,
    chain_analytics,
    suggest_strategies,
    what_if,
)


def suggest(view, **kw):
    base = dict(
        view=view,
        spot=24_000,
        strike_step=50,
        days_to_expiry=5,
        iv=0.13,
        lot_size=75,
        capital=2_000_000,
    )
    return suggest_strategies(SuggestIn(**(base | kw)))


@pytest.mark.parametrize("view", ["bullish", "bearish", "neutral", "volatile"])
def test_every_view_returns_priced_ideas(view):
    ideas = suggest(view)
    assert ideas
    for idea in ideas:
        assert all(leg.units == 75 and leg.price >= 0.05 for leg in idea.legs)
        assert 0 <= idea.probability_of_profit <= 1
        assert idea.max_loss is not None  # every template is a long option or a spread


def test_defined_risk_first_and_risk_rule_flag():
    ideas = suggest("bullish")
    assert [i.name for i in ideas][-1] == "Long call"
    assert ideas[-1].fits_risk_rule is False  # premium of one ATM call exceeds ₹10,000
    assert ideas[0].fits_risk_rule is True
    assert suggest("bullish", capital=None)[0].fits_risk_rule is None


def test_strikes_widen_with_expected_move():
    near = suggest("neutral", days_to_expiry=1)[0]
    far = suggest("neutral", days_to_expiry=30)[0]
    width = lambda idea: max(g.strike for g in idea.legs) - min(g.strike for g in idea.legs)  # noqa: E731
    assert width(far) > width(near)


def test_spread_payoff_is_consistent():
    spread = next(i for i in suggest("bullish") if i.name == "Bull call spread")
    width = (spread.legs[1].strike - spread.legs[0].strike) * 75
    assert spread.max_profit - spread.max_loss == pytest.approx(width, abs=0.05)
    assert spread.net_premium == spread.max_loss


def test_what_if_at_expiry_and_on_date():
    legs = (Leg(kind="call", side=Side.SELL, price=100, strike=24_000, units=75),)
    out = what_if(WhatIfIn(legs=legs, spot=24_000, days_to_expiry=5, iv=0.13, points=5))
    assert len(out["curve"]) == 5
    top = out["curve"][-1]
    assert top["pnl_at_expiry"] == pytest.approx((100 - (top["spot"] - 24_000)) * 75)
    assert out["greeks"]["delta"] < 0 and out["greeks"]["theta"] > 0
    later = what_if(WhatIfIn(legs=legs, spot=24_000, days_to_expiry=5, iv=0.13, days_forward=4))
    assert later["pnl_now"] > out["pnl_now"]  # time decay helps the seller
    higher = what_if(WhatIfIn(legs=legs, spot=24_000, days_to_expiry=5, iv=0.13, iv_change=0.05))
    assert higher["pnl_now"] < out["pnl_now"]


def test_what_if_with_future_and_validation():
    legs = (Leg(kind="future", side=Side.BUY, price=24_000, units=75),)
    out = what_if(WhatIfIn(legs=legs, spot=24_100, days_to_expiry=5, iv=0.13))
    assert out["pnl_now"] == 7_500 and out["greeks"]["delta"] == 75
    with pytest.raises(ValueError, match="expiry"):
        WhatIfIn(legs=legs, spot=1, days_to_expiry=1, iv=0.1, days_forward=2)
    with pytest.raises(ValueError, match="positive"):
        WhatIfIn(legs=legs, spot=1, days_to_expiry=1, iv=0.1, iv_change=-0.2)


def test_buildup_labels():
    assert buildup(5, 100) == "long_buildup"
    assert buildup(-5, 100) == "short_buildup"
    assert buildup(5, -100) == "short_covering"
    assert buildup(-5, -100) == "long_unwinding"
    assert buildup(0, 100) == "oi_added"
    assert buildup(0, -1) == "oi_cut"
    assert buildup(3, 0) == "no_change"


def test_chain_analytics():
    rows = (
        ChainRow(strike=23_900, call_oi=100, put_oi=900, put_volume=50, call_volume=10),
        ChainRow(
            strike=24_000,
            call_oi=500,
            put_oi=600,
            call_iv=0.12,
            put_iv=0.14,
            call_oi_change=50,
            call_ltp_change=-3,
        ),
        ChainRow(strike=24_100, call_oi=1_200, put_oi=100, call_volume=40),
    )
    out = chain_analytics(ChainIn(spot=24_010, rows=rows))
    assert out["pcr_oi"] == round(1_600 / 1_800, 3)
    assert out["pcr_volume"] == 1.0
    assert (out["support"], out["resistance"], out["atm_strike"]) == (23_900, 24_100, 24_000)
    assert out["max_pain"] == 24_000
    assert out["atm_iv_skew"] == pytest.approx(0.02)
    assert out["buildup"][1]["call"] == "short_buildup"
    empty = chain_analytics(ChainIn(spot=100, rows=(ChainRow(strike=100),)))
    assert empty["pcr_oi"] is None and empty["support"] is None


def test_basket_preview_risk_gate():
    condor = (
        Leg(kind="put", side=Side.BUY, price=20, strike=23_600, units=75),
        Leg(kind="put", side=Side.SELL, price=50, strike=23_800, units=75),
        Leg(kind="call", side=Side.SELL, price=50, strike=24_200, units=75),
        Leg(kind="call", side=Side.BUY, price=20, strike=24_400, units=75),
    )
    ok = basket_preview(BasketIn(legs=condor, capital=3_000_000))
    assert ok["net_premium"] == 60 * 75 and ok["estimated_costs"] == 160
    assert ok["allowed"] is True and ok["max_loss"] == -(200 - 60) * 75 - 160
    small = basket_preview(BasketIn(legs=condor, capital=2_000_000))
    assert small["allowed"] is False and "exceeds" in small["reason"]
    naked = basket_preview(BasketIn(legs=condor[1:3], capital=2_000_000))
    assert naked["allowed"] is False and "unlimited" in naked["reason"]


def test_api_routes(tmp_path, costs):
    from fastapi.testclient import TestClient

    from akhand_arth.api import Settings, create_app

    token = "t" * 40
    settings = Settings(
        capital=1_000_000,
        costs=costs,
        owner="o",
        limits={"max_open_risk": 10_000, "max_open_trades": 2, "max_daily_loss": 10_000},
    )
    client = TestClient(
        create_app(settings, token, tmp_path), headers={"Authorization": f"Bearer {token}"}
    )
    body = {
        "view": "neutral",
        "spot": 24_000,
        "strike_step": 50,
        "days_to_expiry": 5,
        "iv": 0.13,
        "lot_size": 75,
    }
    assert client.post("/v1/options/suggest", json=body).json()["ideas"]
    leg = {"kind": "call", "side": "sell", "price": 100, "strike": 24_000, "units": 75}
    reply = client.post(
        "/v1/options/what-if", json={"legs": [leg], "spot": 24_000, "days_to_expiry": 5, "iv": 0.13}
    )
    assert reply.status_code == 200
    reply = client.post(
        "/v1/options/chain", json={"spot": 24_000, "rows": [{"strike": 24_000, "call_oi": 1}]}
    )
    assert reply.json()["resistance"] == 24_000
    reply = client.post("/v1/options/basket", json={"legs": [leg], "capital": 1_000_000})
    assert reply.json()["allowed"] is False
