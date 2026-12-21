from datetime import UTC, datetime, timedelta

import pytest

from akhand_arth.research_departments import (
    market_intelligence_handler,
    quant_research_handler,
    research_handler_registry,
    risk_guardian_handler,
)


def make_payload(now=None, count=25, *, stale=False):
    now = now or datetime.now(UTC)
    end = now - (timedelta(hours=2) if stale else timedelta(seconds=5))
    bars = []
    for index in range(count):
        close = 100 + index
        bars.append(
            {
                "timestamp": (end - timedelta(minutes=(count - index - 1))).isoformat(),
                "open": close - 0.5,
                "high": close + 1,
                "low": close - 1,
                "close": close,
                "volume": 1000 + index * 10,
            }
        )
    return {
        "instrument": "NIFTY",
        "timeframe": "5m",
        "source_ref": "feed:test:sequence:123",
        "bars": bars,
    }


def test_market_intelligence_derives_transparent_bullish_finding():
    now = datetime.now(UTC)
    result = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    assert result["stance"] == "bullish"
    assert result["quality_ok"] is True
    assert result["sma20"] == pytest.approx(114.5)
    assert result["return_pct"] > 0
    assert result["evidence_refs"] == ["feed:test:sequence:123"]


def test_market_intelligence_abstains_on_stale_data():
    now = datetime.now(UTC)
    result = market_intelligence_handler(
        "market-task", make_payload(now, stale=True), clock=lambda: now
    )
    assert result["stance"] == "abstain"
    assert result["quality_ok"] is False
    assert "latest supplied bar is stale" in result["limitations"]


def test_market_intelligence_abstains_with_insufficient_bars():
    now = datetime.now(UTC)
    result = market_intelligence_handler(
        "market-task", make_payload(now, count=5), clock=lambda: now
    )
    assert result["stance"] == "abstain"
    assert result["sma20"] is None
    assert "at least 20 bars are required for the SMA20 rule" in result["limitations"]


def test_market_intelligence_rejects_non_chronological_bars():
    now = datetime.now(UTC)
    payload = make_payload(now)
    payload["bars"][2], payload["bars"][3] = payload["bars"][3], payload["bars"][2]
    with pytest.raises(ValueError, match="strictly chronological"):
        market_intelligence_handler("market-task", payload, clock=lambda: now)


def test_market_intelligence_rejects_naive_timestamp():
    payload = make_payload()
    payload["bars"][-1]["timestamp"] = "2026-12-20T10:00:00"
    with pytest.raises(ValueError, match="timezone-aware"):
        market_intelligence_handler("market-task", payload)


def test_quant_research_uses_scenario_not_probability():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    result = quant_research_handler("quant-task", {"market_finding": market})
    assert result["scenario"] == "trend_continuation_watch"
    assert result["research_score"] == 1.0
    assert result["advisory_only"] is True
    assert any("not a probability" in item for item in result["assumptions"])


def test_quant_research_marks_stale_market_data_insufficient():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now, stale=True), clock=lambda: now
    )
    result = quant_research_handler("quant-task", {"market_finding": market})
    assert result["scenario"] == "insufficient_data"
    assert result["stance"] == "abstain"


def test_risk_guardian_requires_human_review_even_when_checks_pass():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    risk_request = {
        "capital": 2_000_000,
        "risk_fraction": 0.005,
        "entry_price": 100,
        "stop_price": 98,
        "side": "buy",
        "quantity_multiplier": 1,
        "estimated_round_trip_cost": 100,
    }
    result = risk_guardian_handler(
        "risk-task",
        {"market_finding": market, "quant_finding": quant, "risk_request": risk_request},
    )
    assert result["decision"] == "review_required"
    assert result["requires_human_yes_no"] is True
    assert result["paper_only"] is True
    assert "not an execution authorization" in result["reasons"][0]


def test_risk_guardian_vetoes_stale_data_and_untraceable_quant():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now, stale=True), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    altered = dict(quant, evidence_refs=["unrelated:source"])
    result = risk_guardian_handler(
        "risk-task", {"market_finding": market, "quant_finding": altered}
    )
    assert result["decision"] == "veto"
    assert any("freshness" in reason for reason in result["reasons"])
    assert any("traceable" in reason for reason in result["reasons"])


def test_risk_guardian_applies_deterministic_005_percent_risk_gate():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    risk_request = {
        "capital": 2_000_000,
        "risk_fraction": 0.005,
        "entry_price": 100,
        "stop_price": 98,
        "side": "buy",
        "quantity_multiplier": 1,
        "estimated_round_trip_cost": 100,
        "estimated_cost_per_unit": 0,
    }
    result = risk_guardian_handler(
        "risk-task",
        {"market_finding": market, "quant_finding": quant, "risk_request": risk_request},
    )
    assert result["decision"] == "review_required"
    assert result["planned_risk_allowed"] is True
    assert result["risk_ceiling"] == pytest.approx(10_000)


def test_risk_guardian_vetoes_invalid_planned_risk():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    risk_request = {
        "capital": 2_000_000,
        "risk_fraction": 0.005,
        "entry_price": 100,
        "stop_price": 101,
        "side": "buy",
        "quantity_multiplier": 1,
        "estimated_round_trip_cost": 100,
    }
    result = risk_guardian_handler(
        "risk-task",
        {"market_finding": market, "quant_finding": quant, "risk_request": risk_request},
    )
    assert result["decision"] == "veto"
    assert result["planned_risk_allowed"] is False


def test_market_intelligence_rejects_naive_clock():
    payload = make_payload()
    with pytest.raises(ValueError, match="timezone-aware"):
        market_intelligence_handler(
            "market-task", payload, clock=lambda: datetime(2026, 12, 20)
        )


def test_market_intelligence_identifies_bearish_alignment():
    now = datetime.now(UTC)
    payload = make_payload(now)
    for index, bar in enumerate(payload["bars"]):
        close = 200 - index
        bar.update(
            {"open": close + 0.5, "high": close + 1, "low": close - 1, "close": close}
        )
    result = market_intelligence_handler(
        "market-task", payload, clock=lambda: now
    )
    assert result["stance"] == "bearish"
    assert result["return_pct"] < 0


def test_market_intelligence_returns_neutral_when_trend_and_return_conflict():
    now = datetime.now(UTC)
    payload = make_payload(now)
    for bar in payload["bars"]:
        bar.update({"open": 100, "high": 101, "low": 49, "close": 100})
    payload["bars"][5].update({"open": 50, "high": 51, "low": 49, "close": 50})
    payload["bars"][-1].update({"open": 99.5, "high": 101, "low": 98, "close": 99})
    result = market_intelligence_handler(
        "market-task", payload, clock=lambda: now
    )
    assert result["stance"] == "neutral"


def test_market_intelligence_handles_zero_reference_volume():
    now = datetime.now(UTC)
    payload = make_payload(now)
    for bar in payload["bars"][-20:-1]:
        bar["volume"] = 0
    payload["bars"][-1]["volume"] = 0
    result = market_intelligence_handler(
        "market-task", payload, clock=lambda: now
    )
    assert result["volume_ratio"] is None


def test_risk_guardian_vetoes_mismatched_instruments():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    mismatched = dict(quant, instrument="BANKNIFTY")
    result = risk_guardian_handler(
        "risk-task", {"market_finding": market, "quant_finding": mismatched}
    )
    assert result["decision"] == "veto"
    assert any("instrument identifiers differ" in reason for reason in result["reasons"])


def test_market_intelligence_rejects_far_future_bars():
    now = datetime.now(UTC)
    payload = make_payload(now)
    payload["bars"][-1]["timestamp"] = (now + timedelta(hours=1)).isoformat()
    result = market_intelligence_handler(
        "market-task", payload, clock=lambda: now
    )
    assert result["quality_ok"] is False
    assert result["stance"] == "abstain"
    assert any("future" in reason for reason in result["limitations"])


def test_risk_guardian_vetoes_missing_risk_request():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    result = risk_guardian_handler(
        "risk-task", {"market_finding": market, "quant_finding": quant}
    )
    assert result["decision"] == "veto"
    assert "planned risk request is missing" in result["reasons"]



def test_risk_guardian_rechecks_freshness_after_market_stage_delay():
    from datetime import timedelta

    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    result = risk_guardian_handler(
        "risk-task",
        {
            "market_finding": market,
            "quant_finding": quant,
            "risk_request": {
                "capital": 2_000_000,
                "risk_fraction": 0.005,
                "entry_price": 100,
                "stop_price": 98,
                "side": "buy",
                "estimated_round_trip_cost": 100,
            },
            "market_artifact_created_at": (now - timedelta(minutes=60)).isoformat(),
        },
        clock=lambda: now,
    )
    assert result["decision"] == "veto"
    assert any("stale at Risk Guardian" in reason for reason in result["reasons"])


def test_risk_guardian_vetoes_opposite_trade_direction():
    now = datetime.now(UTC)
    payload = make_payload(now)
    for index, bar in enumerate(payload["bars"]):
        close = 200 - index
        bar.update(
            {"open": close + 0.5, "high": close + 1, "low": close - 1, "close": close}
        )
    market = market_intelligence_handler("market-task", payload, clock=lambda: now)
    quant = quant_research_handler("quant-task", {"market_finding": market})
    result = risk_guardian_handler(
        "risk-task",
        {
            "market_finding": market,
            "quant_finding": quant,
            "risk_request": {
                "capital": 2_000_000,
                "risk_fraction": 0.005,
                "entry_price": 100,
                "stop_price": 102,
                "side": "buy",
                "estimated_round_trip_cost": 100,
            },
        },
        clock=lambda: now,
    )
    assert market["stance"] == "bearish"
    assert result["decision"] == "veto"
    assert any(
        "bearish market evidence cannot authorize BUY" in reason
        for reason in result["reasons"]
    )


def test_risk_guardian_vetoes_bullish_evidence_paired_with_sell():
    now = datetime.now(UTC)
    market = market_intelligence_handler(
        "market-task", make_payload(now), clock=lambda: now
    )
    quant = quant_research_handler("quant-task", {"market_finding": market})
    result = risk_guardian_handler(
        "risk-task",
        {
            "market_finding": market,
            "quant_finding": quant,
            "risk_request": {
                "capital": 2_000_000,
                "risk_fraction": 0.005,
                "entry_price": 100,
                "stop_price": 98,
                "side": "sell",
                "quantity_multiplier": 1,
                "estimated_round_trip_cost": 100,
            },
        },
        clock=lambda: now,
    )
    assert market["stance"] == "bullish"
    assert result["decision"] == "veto"
    assert any(
        "bullish market evidence cannot authorize SELL" in reason
        for reason in result["reasons"]
    )

def test_research_handlers_are_registered_for_department_dispatcher():
    handlers = research_handler_registry()
    assert set(handlers) == {
        "market-intelligence",
        "quant-research",
        "risk-guardian",
    }
    assert handlers["market-intelligence"] is market_intelligence_handler
    assert handlers["quant-research"] is quant_research_handler
    assert handlers["risk-guardian"] is risk_guardian_handler
