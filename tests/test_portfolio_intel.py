"""Every engine is checked against an independent calculation or a hand-worked case."""
from datetime import UTC, date, datetime, timedelta
from math import isclose

import numpy as np
import pytest

from akhand_arth.contracts import ApprovalDecision, Side
from akhand_arth.market_data import DepthLevel, DepthSnapshot, EventMetadata
from akhand_arth.portfolio_intel import allocation as al
from akhand_arth.portfolio_intel import correlation as co
from akhand_arth.portfolio_intel import risk_measures as rm
from akhand_arth.portfolio_intel.data import build_panel, check_series
from akhand_arth.portfolio_intel.desk import PaperDesk
from akhand_arth.portfolio_intel.fills import simulate_fill
from akhand_arth.portfolio_intel.greeks import (
    Position,
    by_underlying,
    portfolio_exposure,
    revalue,
    solve_vol,
    worst_case,
)
from akhand_arth.portfolio_intel.guardian import Guardian, Limits, Mode
from akhand_arth.portfolio_intel.hedge import HedgePolicy, futures_lots, rank_hedges, reduction

NOW = datetime(2026, 12, 24, 6, 0, tzinfo=UTC)
R = 0.06


def sample(n=3000, rho=0.6, seed=1):
    rng = np.random.default_rng(seed)
    return rng.multivariate_normal([0, 0, 0], [[1, rho, 0], [rho, 1, 0], [0, 0, 1]], n) * 0.01


# --- data ---------------------------------------------------------------------------------
def test_quality_report_flags_each_problem():
    d = [date(2026, 1, k) for k in (1, 2, 2, 5, 4)]
    r = check_series("x", d, [100, 101, float("nan"), -5, 103])
    assert (r.missing, r.duplicates, r.out_of_order, r.non_positive) == (1, 1, 1, 1)
    assert not r.usable


def test_outlier_is_reported_but_series_stays_usable():
    d = [date(2026, 1, 1) + timedelta(k) for k in range(60)]
    p = list(100 * np.exp(np.cumsum(np.random.default_rng(0).normal(0, 0.005, 60))))
    p[40:] = [x * 0.8 for x in p[40:]]
    r = check_series("x", d, p)
    assert r.outliers == [d[40]] and r.usable


def test_new_york_close_of_the_same_date_is_never_used():
    days = [date(2026, 1, k) for k in (5, 6, 7, 8)]
    india = dict(zip(days, [100, 101, 102, 103], strict=True))
    us = dict(zip([date(2026, 1, 2), *days], [50, 60, 70, 80, 90], strict=True))
    p = build_panel(days, {"IN": india, "US": us}, frozenset({"US"}))
    assert isclose(p.column("US")[-1], 80 / 70 - 1)  # known on the 8th: close of the 7th
    same = build_panel(days, {"IN": india, "US": us})
    assert isclose(same.column("US")[-1], 90 / 80 - 1)


def test_old_prices_are_dropped_not_filled():
    days = [date(2026, 1, k) for k in range(1, 21)]
    a = {d: 100.0 + i for i, d in enumerate(days)}
    b = {d: 50.0 for d in days[:5]}
    assert build_panel(days, {"a": a, "b": b}, max_age_days=2).dates[-1] == days[4]
    with pytest.raises(ValueError):
        build_panel(days, {"a": a, "b": {days[0]: 1.0}}, max_age_days=0)


def test_a_holiday_joins_two_days_for_every_market():
    days = [date(2026, 1, k) for k in range(5, 11)]
    a = {d: 100.0 * 1.1**i for i, d in enumerate(days)}
    b = {d: v for d, v in a.items() if d != days[2]}
    same = build_panel(days, {"a": a, "b": b})
    assert days[2] not in same.dates
    assert np.allclose(same.column("a"), same.column("b"))
    abroad = build_panel(days, {"a": a, "b": b}, frozenset({"b"}))
    assert days[3] not in abroad.dates  # b has nothing new on the day after its holiday
    assert (abroad.column("b") > 0).all()


# --- correlation --------------------------------------------------------------------------
def test_estimators_recover_known_correlation():
    x = sample()
    assert abs(co.pearson(x)[0, 1] - 0.6) < 0.04
    assert abs(co.spearman(x)[0, 1] - 0.58) < 0.05
    ewma = co.to_correlation(co.ewma_covariance(x, 0.99))
    assert abs(ewma[0, 1] - 0.6) < 0.15
    assert abs(co.beta(2 * x[:, 0], x[:, 0]) - 2) < 1e-9


def test_rolling_pair_matches_direct_calculation():
    x = sample(300)
    got = co.rolling_pair(x[:, 0], x[:, 1], 60)
    assert np.isnan(got[58])
    for t in (59, 150, 299):
        assert isclose(got[t], np.corrcoef(x[t - 59 : t + 1, 0], x[t - 59 : t + 1, 1])[0, 1],
                       abs_tol=1e-9)
    assert np.isnan(co.rolling_pair(x[:, 0], x[:, 1], 999)).all()


def test_dcc_follows_a_real_change_in_correlation():
    x = np.vstack([sample(700, 0.8, 1), sample(700, 0.0, 2)])[:, :2]
    fit = co.fit_dcc(x)
    assert fit.correlations[400:690, 0, 1].mean() > fit.correlations[900:, 0, 1].mean() + 0.4
    assert np.linalg.eigvalsh(fit.next_correlation).min() > 0


def test_tail_dependence_bounds():
    x = sample(4000)
    assert co.lower_tail_dependence(x[:, 0], x[:, 0]) == 1
    assert co.lower_tail_dependence(x[:, 0], x[:, 2]) < 0.12


def test_breakdown_alert_fires_on_change_and_not_on_noise():
    a, b = sample(120, 0.95, 3), sample(20, 0.0, 4)
    x = np.vstack([a, b])
    assert co.breakdown_alert(x[:, 0], x[:, 1]).triggered
    calm = sample(140, 0.9, 5)
    assert not co.breakdown_alert(calm[:, 0], calm[:, 1]).triggered
    with pytest.raises(ValueError):
        co.breakdown_alert(x[:50, 0], x[:50, 1])


def test_bad_correlation_inputs():
    with pytest.raises(ValueError):
        co.pearson(np.ones((10, 2)))
    with pytest.raises(ValueError):
        co.ewma_covariance(sample(10), 1.0)
    with pytest.raises(ValueError):
        co.beta(np.arange(5.0), np.ones(5))
    with pytest.raises(ValueError):
        co.lower_tail_dependence(np.arange(5.0), np.arange(5.0), 0.01)


# --- allocation ---------------------------------------------------------------------------
def test_ledoit_wolf_matches_scikit_learn():
    lw = pytest.importorskip("sklearn.covariance").ledoit_wolf
    x = sample(80)
    ours, k = al.ledoit_wolf(x)
    theirs, k2 = lw(x)
    assert np.allclose(ours, theirs) and isclose(k, k2)


def test_two_asset_minimum_variance_has_the_textbook_answer():
    cov = np.array([[0.04, 0.006], [0.006, 0.01]])
    w = al.allocate("min_variance", ["a", "b"], cov, al.Constraints(max_weight=1))
    assert abs(w[0] - (0.01 - 0.006) / (0.04 + 0.01 - 0.012)) < 1e-4


def test_risk_parity_equalises_risk_and_diversification_beats_equal_weight():
    cov = np.diag([0.04, 0.01, 0.0025])
    free = al.Constraints(max_weight=1)
    w = al.allocate("risk_parity", list("abc"), cov, free)
    assert np.allclose(al.risk_contributions(w, cov), 1 / 3, atol=1e-3)
    d = al.allocate("max_diversification", list("abc"), cov, free)

    def ratio(v):
        return v @ np.sqrt(np.diag(cov)) / (v @ cov @ v) ** 0.5

    assert ratio(d) > ratio(np.full(3, 1 / 3))


def test_caps_hold_and_impossible_caps_raise():
    names = ["NIFTY", "BANK", "GOLD"]
    cov = np.array([[1, 0.9, 0], [0.9, 1.1, 0], [0, 0, 4.0]])
    c = al.Constraints(max_weight=0.7, max_correlated=0.4)
    w = al.allocate("min_variance", names, cov, c)
    assert w[0] + w[1] <= 0.4 + 1e-5
    g = al.Constraints(0.7, group_caps={"eq": 0.3}, groups={"NIFTY": "eq", "BANK": "eq"})
    assert al.allocate("min_variance", names, cov, g)[:2].sum() <= 0.3 + 1e-5
    with pytest.raises(ValueError):
        al.allocate("min_variance", names, cov, al.Constraints(max_weight=0.2))


def test_covariance_validation():
    with pytest.raises(ValueError):
        al.assert_psd(np.array([[1, 2], [2, 1.0]]))
    with pytest.raises(ValueError):
        al.assert_psd(np.array([[1, np.nan], [np.nan, 1.0]]))
    with pytest.raises(ValueError):
        al.allocate("best", ["a"], np.eye(1))
    with pytest.raises(ValueError):
        al.ledoit_wolf(np.ones((1, 2)))


def test_risk_budget_moves_money_to_cash():
    x = sample()
    w = np.full(3, 1 / 3)
    small = al.scale_to_risk_budget(w, x, 0.005)
    assert small.sum() < 1 and isclose(rm.expected_shortfall(x @ small), 0.005, rel_tol=1e-6)
    assert np.allclose(al.scale_to_risk_budget(w, x, 1.0), w)


# --- risk measures ------------------------------------------------------------------------
def test_risk_measures_by_hand():
    r = np.array([-0.10, -0.05] + [0.01] * 38)
    assert isclose(rm.expected_shortfall(r, 0.95), 0.075)
    assert rm.value_at_risk(r, 0.95) < 0.075
    assert isclose(rm.max_drawdown(np.array([0.1, -0.5, 0.2])), 0.5)
    s = rm.summary(r)
    assert s["max_drawdown"] > 0 and s["es_97_5"] == pytest.approx(0.10)


def test_bootstrap_is_repeatable_and_needs_history():
    r = sample()[:, 0]
    a, b = rm.block_bootstrap(r, paths=200), rm.block_bootstrap(r, paths=200)
    assert np.array_equal(a, b) and len(a) == 200
    with pytest.raises(ValueError):
        rm.block_bootstrap(r[:5])


# --- Greeks -------------------------------------------------------------------------------
def strangle(units=-65.0, f=25000.0, years=30 / 365):
    from akhand_arth.options import black_scholes

    return [
        Position("NIFTY", kind, units, f,
                 black_scholes(kind, f, k, years, R, 0.13, R).price, k, years, 0.13)
        for kind, k in (("call", 25800.0), ("put", 24200.0))
    ]


def test_greeks_agree_with_bumped_revaluation():
    book = [*strangle(), Position("NIFTY", "future", 65, 25000, 25000)]
    e = portfolio_exposure(book, R)
    h = 1e-3
    up, down = revalue(book, R, h), revalue(book, R, -h)
    assert isclose(e.delta, (up - down) / (2 * h) / 100, rel_tol=1e-3)
    assert isclose(e.gamma, (up + down) / h**2 / 1e4, rel_tol=1e-3)
    assert isclose(e.vega, (revalue(book, R, 0, 0.1) - revalue(book, R, 0, -0.1)) / 0.2,
                   rel_tol=1e-3)
    assert isclose(e.theta, revalue(book, R, 0, 0, 0.01) / 0.01, rel_tol=1e-2)


def test_implied_volatility_round_trip():
    p = strangle()[0]
    assert isclose(solve_vol("call", p.price, p.forward, p.strike, p.years, R), 0.13, abs_tol=1e-6)


def test_beta_weighting_and_separate_underlyings():
    book = [Position("NIFTY", "future", 65, 25000, 25000),
            Position("BANK", "future", -30, 60000, 60000)]
    assert set(by_underlying(book, R)) == {"NIFTY", "BANK"}
    e = portfolio_exposure(book, R, {"BANK": 1.2})
    assert isclose(e.delta, 65 * 250 - 30 * 600 * 1.2)


def test_naked_strangle_loses_far_more_than_greeks_suggest():
    loss, scenario = worst_case(strangle(), R)
    assert loss < -50_000 and abs(scenario[0]) == 0.10


# --- hedge --------------------------------------------------------------------------------
def test_policy_band_gap_and_urgency():
    p = HedgePolicy(outer=5000, inner=2000, min_gap=2)
    assert not p.due(4999, None)
    assert p.due(6000, None) and not p.due(6000, 1) and p.due(6000, 2)
    assert p.due(-10001, 0)
    with pytest.raises(ValueError):
        HedgePolicy(outer=1, inner=1)


def test_futures_lots():
    assert futures_lots(-40, 100, 20) == 2  # the worked example in the specification
    assert futures_lots(40, 100, 20) == -2
    assert futures_lots(-40, 100, 20, inner=25) == 1
    assert futures_lots(3, 100, 20) == 0


def test_futures_hedge_is_marked_incomplete_and_wings_win():
    book = strangle()
    wings = [Position(p.underlying, p.kind, 65, p.forward, 0, p.strike + (300 if p.kind == "call"
                      else -300), p.years, p.vol) for p in book]
    fut = [Position("NIFTY", "future", 65, 25000, 25000)]
    ranked = rank_hedges(book, {"futures": (fut, 100), "wings": (wings, 500)}, R, 20000)
    assert ranked[0].name == "wings" and ranked[0].complete
    assert not next(c for c in ranked if c.name == "futures").complete


def test_reduction_halves_every_leg():
    book = strangle()
    e = portfolio_exposure([*book, *reduction(book, 0.5)], R)
    assert isclose(e.vega, portfolio_exposure(book, R).vega / 2)
    with pytest.raises(ValueError):
        reduction(book, 0)


# --- guardian -----------------------------------------------------------------------------
def test_guardian_has_no_one_percent_mode():
    with pytest.raises(ValueError):
        Limits(trade_risk=0.01)


def test_feed_failure_blocks_even_a_good_hedge_and_recovers():
    g = Guardian()
    assert g.observe(NOW, NOW - timedelta(minutes=1), 0) is Mode.SAFE
    book = strangle()
    v = g.review(book, [*book, *reduction(book, 0.5)], R, 0, 0)
    assert not v.allowed and "safe mode" in v.reasons[0]
    assert g.observe(NOW, None, 0) is Mode.SAFE
    assert g.observe(NOW, NOW + timedelta(seconds=5), 0) is Mode.SAFE
    assert g.observe(NOW, NOW, 0) is Mode.NORMAL


def test_kill_switch_allows_only_risk_reduction_until_a_person_resets():
    g = Guardian()
    assert g.observe(NOW, NOW, -30_000) is Mode.KILLED
    assert g.observe(NOW, NOW, 0) is Mode.KILLED
    book = strangle()
    assert not g.review(book, [*book, *strangle()], R, 0, 0).allowed
    assert g.review(book, [*book, *reduction(book, 0.5)], R, 0, 0).allowed
    with pytest.raises(ValueError):
        g.reset(NOW, " ")
    g.reset(NOW, "Dr. Jakhar")
    assert g.mode is Mode.NORMAL and len(g.log) == 2


def test_guardian_rejects_naked_selling_wide_spread_and_margin():
    g = Guardian()
    v = g.review([], strangle(), R, margin_after=1_900_000, spread=0.2)
    assert not v.allowed and len(v.reasons) == 3 and v.worst_loss > 10_000
    assert g.review([], [], R, 0, 0).allowed
    assert set(g.describe(strangle(), R)) == {"delta", "gamma", "theta", "vega", "rho"}


# --- fills and desk -----------------------------------------------------------------------
def depth(when=NOW, bids=((99, 100), (98, 100)), asks=((101, 100), (102, 100))):
    m = EventMetadata(
        source_id="t", venue="NSE", instrument_id="X", event_time=when, received_at=when,
        sequence_id=1, provenance="vendor", entitled=True,
    )
    return DepthSnapshot(
        metadata=m, bids=[DepthLevel(price=p, quantity=q) for p, q in bids],
        asks=[DepthLevel(price=p, quantity=q) for p, q in asks],
    )


def test_fill_walks_the_book_and_leaves_a_remainder():
    f = simulate_fill(depth(), Side.BUY, 75, 25, NOW)
    assert f.status == "filled" and isclose(f.average, (50 * 101 + 25 * 102) / 75)
    assert simulate_fill(depth(), Side.BUY, 150, 25, NOW).status == "partial"
    assert simulate_fill(depth(), Side.SELL, 75, 25, NOW, limit=99).units == 50


def test_fill_rejections():
    late = NOW + timedelta(minutes=1)
    assert "stale" in simulate_fill(depth(), Side.BUY, 25, 25, late).reason
    assert "lots" in simulate_fill(depth(), Side.BUY, 30, 25, NOW).reason
    assert "one-sided" in simulate_fill(depth(asks=()), Side.BUY, 25, 25, NOW).reason
    assert "depth" in simulate_fill(depth(), Side.BUY, 75, 75, NOW, limit=101).reason


def desk():
    d = PaperDesk(Guardian(), HedgePolicy(outer=8000, inner=2000), R, lots={"NIFTY": 65})
    d.book = [*strangle(), Position("NIFTY", "future", 65, 25000, 25000)]
    return d


FLAT = {"sell future": ([Position("NIFTY", "future", -65, 25000, 25000)], 700.0)}
BIG = ((24999, 1000),), ((25001, 1000),)


def test_desk_needs_yes_and_uses_each_proposal_once():
    d = desk()
    p = d.propose(NOW, NOW, 0, FLAT)
    assert p and p.choice.name == "sell future"
    fills = d.decide(p.proposal_id, ApprovalDecision.YES, "owner", NOW, [depth(NOW, *BIG)])
    assert fills[0].status == "filled" and fills[0].average == 24999
    with pytest.raises(KeyError):
        d.decide(p.proposal_id, ApprovalDecision.YES, "owner", NOW, [depth(NOW, *BIG)])
    assert d.propose(NOW, NOW, 0, FLAT) is None  # back inside the band
    truth = {("NIFTY", "call", 25800.0): -65, ("NIFTY", "put", 24200.0): -65}
    assert d.reconcile(truth) == []
    assert d.reconcile({}) == sorted(truth)


def test_desk_no_expiry_and_dead_feed_change_nothing():
    d = desk()
    n = len(d.book)
    p = d.propose(NOW, NOW, 0, FLAT)
    assert d.decide(p.proposal_id, ApprovalDecision.NO, "owner", NOW, []) == []
    p = d.propose(NOW, NOW, 0, FLAT)
    late = NOW + timedelta(minutes=5)
    assert d.decide(p.proposal_id, ApprovalDecision.YES, "owner", late, []) == []
    p = d.propose(NOW, NOW, 0, FLAT)
    with pytest.raises(ValueError):
        d.decide(p.proposal_id, ApprovalDecision.YES, "owner", NOW, [])
    assert d.propose(NOW, NOW - timedelta(hours=1), 0, FLAT) is None
    assert len(d.book) == n
