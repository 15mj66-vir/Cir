from __future__ import annotations

from datetime import UTC, date, datetime

import pytest

import akhand_arth.portfolio as portfolio
import akhand_arth.portfolio_data_authorization as authorization

NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)
DAY = date(2026, 1, 5)
_DEFAULT_SESSIONS = object()


def manifest(symbol="NIFTY", **changes):
    value = {
        "portfolio_symbol": symbol,
        "session_timezone": "Asia/Kolkata",
        "currency": "INR",
        "fx_to_inr": 1.0,
        "fx_as_of": DAY.isoformat(),
        "entitlement_verified": True,
        "adjusted": True,
    }
    value.update(changes)
    return value


def source(symbol="NIFTY", **manifest_changes):
    return {
        "manifest": manifest(symbol, **manifest_changes),
        "bars": [
            {
                "timestamp": "2026-01-05T09:15:00+05:30",
                "session_id": "S1",
                "open": 100.0,
                "high": 105.0,
                "low": 99.0,
                "close": 103.0,
                "volume": 1000,
            },
            {
                "timestamp": "2026-01-05T09:16:00+05:30",
                "session_id": "S1",
                "open": 103.0,
                "high": 106.0,
                "low": 102.0,
                "close": 104.0,
                "volume": 1200,
            },
        ],
    }


def loaded(*sources):
    return {"authorized": True, "sources": {f"source-{i}": item for i, item in enumerate(sources)}}


def run(
    monkeypatch, payload, *, symbols=("NIFTY", "GOLD"), sessions=_DEFAULT_SESSIONS
):
    monkeypatch.setattr(
        authorization,
        "load_authorized_portfolio_artifacts",
        lambda *args, **kwargs: payload,
    )
    return authorization.run_authorized_daily_portfolio_research(
        object(),
        artifact_root="unused",
        evidence_id="evidence",
        dataset_sha256="a" * 64,
        now=NOW,
        symbols=symbols,
        expected_sessions=(
            {"NIFTY": [DAY], "GOLD": [DAY]}
            if sessions is _DEFAULT_SESSIONS
            else sessions
        ),
    )


def test_authorized_daily_research_blocks_upstream_denial(monkeypatch):
    result = run(monkeypatch, {"authorized": False, "status": "blocked"})
    assert not result["authorized"]
    assert result["portfolio_snapshot"] is None


@pytest.mark.parametrize("symbols", [["NIFTY", "GOLD"], ("NIFTY",), ("NIFTY", "NIFTY")])
def test_authorized_daily_research_rejects_invalid_symbol_selection(monkeypatch, symbols):
    result = run(monkeypatch, loaded(), symbols=symbols)
    assert not result["authorized"]
    assert "symbols" in result["reasons"][0] or "unique" in result["reasons"][0]


@pytest.mark.parametrize("sessions", [None, {}, {"NIFTY": ["2026-01-05"]}])
def test_authorized_daily_research_requires_dated_session_calendar(monkeypatch, sessions):
    result = run(monkeypatch, loaded(source("NIFTY"), source("GOLD")), sessions=sessions)
    assert not result["authorized"]


@pytest.mark.parametrize(
    "changes",
    [
        {"currency": ""},
        {"fx_to_inr": 0},
        {"fx_to_inr": float("inf")},
        {"fx_to_inr": True},
        {"fx_as_of": "bad-date"},
        {"entitlement_verified": False},
        {"adjusted": False},
        {"session_timezone": "Not/AZone"},
    ],
)
def test_authorized_daily_research_rejects_bad_manifest_provenance(monkeypatch, changes):
    result = run(monkeypatch, loaded(source("NIFTY", **changes), source("GOLD")))
    assert not result["authorized"]
    assert result["portfolio_snapshot"] is None


def test_authorized_daily_research_rejects_missing_and_unselected_symbols(monkeypatch):
    missing = run(monkeypatch, loaded(source("NIFTY")))
    assert not missing["authorized"]
    assert "do not cover" in missing["reasons"][0]
    unselected = run(
        monkeypatch,
        loaded(source("NIFTY"), source("GOLD")),
        symbols=("NIFTY", "SILVER"),
    )
    assert not unselected["authorized"]
    assert "outside selected" in unselected["reasons"][0]


def test_authorized_daily_research_rejects_duplicate_symbol_sources(monkeypatch):
    result = run(monkeypatch, loaded(source("NIFTY"), source("NIFTY"), source("GOLD")))
    assert not result["authorized"]
    assert "multiple source artifacts" in result["reasons"][0]


def test_authorized_daily_research_rejects_invalid_and_duplicate_timestamps(monkeypatch):
    bad_stamp = source("NIFTY")
    bad_stamp["bars"][0]["timestamp"] = "not-a-timestamp"
    result = run(monkeypatch, loaded(bad_stamp, source("GOLD")))
    assert not result["authorized"]
    assert "invalid candle timestamp" in result["reasons"][0]

    duplicate = source("NIFTY")
    duplicate["bars"][1]["timestamp"] = duplicate["bars"][0]["timestamp"]
    result = run(monkeypatch, loaded(duplicate, source("GOLD")))
    assert not result["authorized"]
    assert "duplicate candle timestamps" in result["reasons"][0]


def test_authorized_daily_research_rejects_multiple_sessions_and_bad_ohlcv(monkeypatch):
    mixed = source("NIFTY")
    mixed["bars"][1]["session_id"] = "S2"
    result = run(monkeypatch, loaded(mixed, source("GOLD")))
    assert not result["authorized"]
    assert "multiple session IDs" in result["reasons"][0]

    invalid = source("NIFTY")
    invalid["bars"][0]["high"] = 90
    result = run(monkeypatch, loaded(invalid, source("GOLD")))
    assert not result["authorized"]
    assert "requires at least 61 eligible daily bars" in result["reasons"][0]


def test_authorized_daily_research_rejects_non_date_expected_session(monkeypatch):
    result = run(
        monkeypatch,
        loaded(source("NIFTY"), source("GOLD")),
        sessions={"NIFTY": ["2026-01-05"], "GOLD": [DAY]},
    )
    assert not result["authorized"]
    assert "date objects" in result["reasons"][0]


def test_authorized_daily_research_returns_paper_snapshot(monkeypatch):
    marker = object()
    monkeypatch.setattr(portfolio, "run_daily_portfolio_research", lambda *a, **k: marker)
    result = run(monkeypatch, loaded(source("NIFTY"), source("GOLD")))
    assert result["authorized"]
    assert result["portfolio_snapshot"] is marker
    assert result["trade_approval_required"] is True
    assert result["broker_orders_enabled"] is False


def test_authorized_daily_research_converts_engine_validation_error_to_block(monkeypatch):
    def fail(*args, **kwargs):
        raise ValueError("insufficient aligned history")

    monkeypatch.setattr(portfolio, "run_daily_portfolio_research", fail)
    result = run(monkeypatch, loaded(source("NIFTY"), source("GOLD")))
    assert not result["authorized"]
    assert "insufficient aligned history" in result["reasons"][0]
