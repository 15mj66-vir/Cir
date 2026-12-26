from __future__ import annotations

import pytest

from akhand_arth.exchange_source_registry import (
    OFFICIAL_EXCHANGE_SOURCES,
    get_official_exchange_sources,
    validate_data_entitlement,
)


@pytest.mark.parametrize("exchange", ["NSE", "BSE", "MCX", " nSe "])
def test_official_exchange_source_catalogue_is_available(exchange: str) -> None:
    result = get_official_exchange_sources(exchange)
    assert "calendar" in result
    assert "market_data" in result
    assert "historical_data" in result
    assert "usage_policy" in result


def test_source_catalogue_is_defensive_copy() -> None:
    result = get_official_exchange_sources("NSE")
    result["calendar"]["url"] = "https://attacker.invalid"
    assert OFFICIAL_EXCHANGE_SOURCES["NSE"]["calendar"]["url"] != result["calendar"]["url"]


@pytest.mark.parametrize("exchange", ["", "UNKNOWN", None])
def test_unknown_exchange_rejected(exchange) -> None:
    with pytest.raises(ValueError):
        get_official_exchange_sources(exchange)


def _entitlement() -> dict[str, object]:
    return {
        "exchange": "NSE",
        "data_product": "historical_eod",
        "intended_use": "research",
        "agreement_status": "active",
        "provider_verified": True,
        "redistribution_allowed": False,
        "expires_at": "2027-12-31T23:59:59Z",
        "evidence_ref": "agreement-001",
    }


def test_matching_active_entitlement_allows_declared_research_use() -> None:
    result = validate_data_entitlement(
        _entitlement(), exchange="NSE", data_product="historical_eod",
        intended_use="research",
    )
    assert result["allowed"] is True
    assert result["live_trading_enabled"] is False


@pytest.mark.parametrize(
    "change, reason",
    [
        (lambda item: item.update({"exchange": "BSE"}), "entitlement_exchange_mismatch"),
        (lambda item: item.update({"data_product": "tick"}), "entitlement_data_product_mismatch"),
        (
            lambda item: item.update({"intended_use": "redistribution"}),
            "entitlement_intended_use_mismatch",
        ),
        (lambda item: item.update({"agreement_status": "expired"}), "agreement_not_active"),
        (
            lambda item: item.update({"provider_verified": False}),
            "provider_entitlement_not_verified",
        ),
        (lambda item: item.update({"expires_at": None}), "entitlement_expiry_missing"),
        (lambda item: item.update({"evidence_ref": None}), "agreement_evidence_missing"),
    ],
)
def test_entitlement_mismatch_fails_closed(change, reason: str) -> None:
    item = _entitlement()
    change(item)
    result = validate_data_entitlement(
        item, exchange="NSE", data_product="historical_eod", intended_use="research",
    )
    assert result == {"allowed": False, "reason": reason}


def test_redistribution_requires_explicit_permission() -> None:
    item = _entitlement()
    item["intended_use"] = "redistribution"
    result = validate_data_entitlement(
        item, exchange="NSE", data_product="historical_eod",
        intended_use="redistribution",
    )
    assert result["reason"] == "redistribution_not_authorized"


def test_missing_entitlement_fails_closed() -> None:
    assert validate_data_entitlement(
        None, exchange="NSE", data_product="tick", intended_use="research",
    ) == {"allowed": False, "reason": "entitlement_record_missing"}


def test_invalid_entitlement_arguments_rejected() -> None:
    for args in [
        {"exchange": "", "data_product": "x", "intended_use": "research"},
        {"exchange": "NSE", "data_product": "", "intended_use": "research"},
        {"exchange": "NSE", "data_product": "x", "intended_use": ""},
    ]:
        with pytest.raises(ValueError):
            validate_data_entitlement(_entitlement(), **args)


@pytest.mark.parametrize(
    "expiry, reason",
    [
        ("not-a-date", "entitlement_expiry_invalid"),
        ("2027-12-31T23:59:59", "entitlement_expiry_timezone_missing"),
        ("2020-01-01T00:00:00+00:00", "entitlement_expired"),
    ],
)
def test_invalid_or_expired_entitlement_fails_closed(expiry: str, reason: str) -> None:
    item = _entitlement()
    item["expires_at"] = expiry
    result = validate_data_entitlement(
        item, exchange="NSE", data_product="historical_eod", intended_use="research",
    )
    assert result == {"allowed": False, "reason": reason}
