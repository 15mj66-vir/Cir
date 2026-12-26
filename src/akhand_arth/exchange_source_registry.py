"""Official exchange source catalogue and licensing gates.

This registry records discovered official entry points. It deliberately does
not scrape pages, infer API endpoints, or imply that public visibility grants
data-use rights.
"""
from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

OFFICIAL_EXCHANGE_SOURCES: dict[str, dict[str, Any]] = {
    "NSE": {
        "calendar": {
            "url": "https://archives.nseindia.com/content/circulars/CMTR71775.pdf",
            "format": "pdf_circular",
            "publication_ref": "NSE/CMTR/71775",
            "publication_date": "2025-12-12",
            "scope": ["capital_market"],
            "signature_scheme": "not_published_or_not_verified",
            "retrieval_mode": "official_document_download",
        },
        "market_data": {
            "url": "https://www.nse.in/static/market-data/real-time-data-subscription",
            "format": "subscription_catalogue",
            "levels": ["level_1", "level_2", "level_3", "tick_by_tick"],
            "tick_by_tick_order_book": True,
            "retrieval_mode": "contracted_feed",
        },
        "historical_data": {
            "url": "https://betanseapi.nseindia.com/static/market-data/eod-historical-data-subscription",
            "format": "subscription_catalogue",
            "retrieval_mode": "contracted_delivery",
        },
        "usage_policy": {
            "url": "https://www.nseindia.in/static/market-data/nse-data-policy",
            "format": "policy_page",
            "agreement_required_for_subscriber_access": True,
        },
    },
    "BSE": {
        "calendar": {
            "url": None,
            "format": None,
            "status": "official_calendar_endpoint_not_yet_verified",
            "signature_scheme": "unknown",
            "retrieval_mode": "manual_source_discovery_required",
        },
        "market_data": {
            "url": "https://marketdata.bseindia.com/",
            "format": "subscriber_portal",
            "products": ["equity", "equity_derivatives", "corporate", "indices_ohlc", "delayed"],
            "registration_and_agreement_required": True,
            "retrieval_mode": "contracted_api_or_feed",
        },
        "historical_data": {
            "url": "https://www.bseindia.com/downloads1/Information_Products_Pricing_Sheet.pdf",
            "format": "product_tariff",
            "retrieval_mode": "contracted_delivery",
        },
        "usage_policy": {
            "url": None,
            "format": None,
            "status": "separate_current_terms_review_required",
        },
    },
    "MCX": {
        "calendar": {
            "url": "https://www.mcxindia.com/market-operations/trading-surveillance/trading-holidays",
            "format": "official_html_page",
            "signature_scheme": "not_published_or_not_verified",
            "retrieval_mode": "official_page_review",
        },
        "market_data": {
            "url": "https://www.mcxindia.com/market-operations",
            "format": "data_feed_information",
            "retrieval_mode": "subscription_process",
        },
        "historical_data": {
            "url": "https://www.mcxindia.com/market-data/historical-data",
            "format": "interactive_historical_data_page",
            "retrieval_mode": "manual_or_authorized_download",
            "public_api_documented": False,
        },
        "usage_policy": {
            "url": "https://www.mcxindia.com/education-training/policy-for-sharing-data",
            "format": "policy_page",
            "status": "terms_review_required_before_ingestion",
        },
    },
}


def get_official_exchange_sources(exchange: str) -> dict[str, Any]:
    """Return a defensive copy of one exchange's source catalogue."""
    if not isinstance(exchange, str) or not exchange.strip():
        raise ValueError("exchange must be a non-empty string")
    normalized = exchange.strip().upper()
    if normalized not in OFFICIAL_EXCHANGE_SOURCES:
        raise ValueError(f"unsupported exchange: {normalized}")
    import copy

    return copy.deepcopy(OFFICIAL_EXCHANGE_SOURCES[normalized])


def validate_data_entitlement(
    entitlement: Mapping[str, Any] | None,
    *,
    exchange: str,
    data_product: str,
    intended_use: str,
) -> dict[str, Any]:
    """Fail closed unless an explicit, current agreement covers the intended use."""
    if not isinstance(entitlement, Mapping):
        return {"allowed": False, "reason": "entitlement_record_missing"}
    if not isinstance(exchange, str) or not exchange.strip():
        raise ValueError("exchange must be a non-empty string")
    if not isinstance(data_product, str) or not data_product.strip():
        raise ValueError("data_product must be a non-empty string")
    if not isinstance(intended_use, str) or not intended_use.strip():
        raise ValueError("intended_use must be a non-empty string")

    required = {
        "exchange": exchange.strip().upper(),
        "data_product": data_product.strip(),
        "intended_use": intended_use.strip(),
    }
    for key, expected in required.items():
        if entitlement.get(key) != expected:
            return {"allowed": False, "reason": f"entitlement_{key}_mismatch"}
    if entitlement.get("agreement_status") != "active":
        return {"allowed": False, "reason": "agreement_not_active"}
    if entitlement.get("provider_verified") is not True:
        return {"allowed": False, "reason": "provider_entitlement_not_verified"}
    if entitlement.get("redistribution_allowed") is not True and intended_use == "redistribution":
        return {"allowed": False, "reason": "redistribution_not_authorized"}
    expires_at = entitlement.get("expires_at")
    if not isinstance(expires_at, str):
        return {"allowed": False, "reason": "entitlement_expiry_missing"}
    try:
        expiry = datetime.fromisoformat(expires_at.replace("Z", "+00:00"))
    except ValueError:
        return {"allowed": False, "reason": "entitlement_expiry_invalid"}
    if expiry.tzinfo is None or expiry.utcoffset() is None:
        return {"allowed": False, "reason": "entitlement_expiry_timezone_missing"}
    if expiry <= datetime.now(UTC):
        return {"allowed": False, "reason": "entitlement_expired"}
    if entitlement.get("evidence_ref") is None:
        return {"allowed": False, "reason": "agreement_evidence_missing"}
    return {
        "allowed": True,
        "reason": "explicit_entitlement_record_matches",
        "research_only": True,
        "live_trading_enabled": False,
    }
