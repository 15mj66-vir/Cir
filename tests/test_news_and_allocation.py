from datetime import timedelta

import pytest
from conftest import NOW

from akhand_arth.allocation import AllocationLimits, AllocationRequest, OpenRisk, allocate
from akhand_arth.news_events import EventKind, NewsItem, ScheduledEvent, assess_news, classify


def item(headline, **kw):
    at = NOW - timedelta(hours=1)
    return NewsItem(**{"headline": headline, "source_ref": "s", "published_at": at,
                       "received_at": at, "licensed": True} | kw)


@pytest.mark.parametrize(("text", "kind", "tone"), [
    ("RBI announces repo rate cut", EventKind.CENTRAL_BANK, "positive"),
    ("Union Budget raises import duty", EventKind.BUDGET_POLICY, "neutral"),
    ("Infosys Q2 net profit beats estimates", EventKind.RESULTS, "positive"),
    ("SEBI probe into broker", EventKind.REGULATORY, "negative"),
    ("Board approves; bonus issue record date", EventKind.CORPORATE_ACTION, "neutral"),
    ("Strong demand but weak margins", EventKind.OTHER, "mixed"),
    ("Company wins award for warehouse", EventKind.OTHER, "positive"),  # not "war"
])
def test_classify(text, kind, tone):
    assert classify(text) == (kind, tone)


def test_bad_news_items_are_ignored_with_a_reason():
    old = NOW - timedelta(days=3)
    later = NOW + timedelta(minutes=1)
    r = assess_news([
        item("Fraud at bank"), item("fraud  at BANK"), item("Unlicensed", licensed=False),
        item("Old story", published_at=old, received_at=old),
        item("Tomorrow story", received_at=later), item("Other firm", instruments=["Y"]),
    ], [], "X", NOW)
    assert [n.headline for n in r.used] == ["Fraud at bank"] and r.event_risk
    assert [i.split(": ")[1] for i in r.ignored] == [
        "duplicate", "source not licensed", "too old", "received in the future",
        "about another instrument"]
    with pytest.raises(ValueError):
        item("Impossible", received_at=old)


@pytest.mark.parametrize(("minutes", "impact", "names", "blocked"), [
    (30, "high", [], True), (-20, "high", ["X"], True), (90, "high", [], False),
    (-40, "high", [], False), (30, "medium", [], False), (30, "high", ["Y"], False)])
def test_blackout(minutes, impact, names, blocked):
    e = ScheduledEvent(name="RBI", starts_at=NOW + timedelta(minutes=minutes), impact=impact,
                       source_ref="s", instruments=names)
    assert assess_news([], [e], "X", NOW).blackout is blocked


LIMITS = AllocationLimits(capital=2_000_000)


def ask(i, name, priority=0.0, **kw):
    return AllocationRequest(**{"trade_id": i, "instrument": name, "lots": 10,
                                "planned_loss": 10_000, "notional": 100_000,
                                "priority": priority} | kw)


def test_correlated_trades_share_one_budget_and_unknown_counts_as_correlated():
    a, b = allocate([ask("1", "A", 1), ask("2", "B")], LIMITS, correlations={("A", "B"): 0.9})
    assert (a.lots, b.lots) == (10, 0)
    a, b = allocate([ask("1", "A", 1), ask("2", "B")], LIMITS)
    assert (a.lots, b.lots) == (10, 0)
    a, b = allocate([ask("1", "A", 1), ask("2", "B")], LIMITS, correlations={("B", "A"): 0.1})
    assert (a.lots, b.lots) == (10, 10) and not a.reasons


def test_priority_total_and_capital_limits():
    names = "ABCDEF"
    free = {(x, y): 0.0 for x in names for y in names if x != y}
    got = allocate([ask(n, n, priority=i) for i, n in enumerate(names)], LIMITS,
                   correlations=free)
    assert [g.trade_id for g in got] == list("FEDCBA")
    assert sum(g.planned_loss for g in got) <= 40_000
    big = allocate([ask("1", "A", notional=4_000_000)], LIMITS)[0]
    assert big.lots == 5 and big.reasons == ["capital limit"]
    held = [OpenRisk(instrument="A", planned_loss=5_000, notional=0)]
    assert allocate([ask("1", "A")], LIMITS, held)[0].lots == 5
    assert allocate([ask("1", "A", planned_loss=50_000)], LIMITS)[0].planned_loss <= 10_000
    with pytest.raises(ValueError):
        allocate([ask("1", "A"), ask("1", "B")], LIMITS)
