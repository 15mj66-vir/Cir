from __future__ import annotations

import pytest

from akhand_arth.historical_data_reconciliation import (
    reconcile_historical_sources,
)


def bars(closes: list[float]) -> list[dict[str, object]]:
    result = []
    for index, close in enumerate(closes):
        result.append({
            "timestamp": f"2026-01-05T09:{15 + index:02d}:00+05:30",
            "open": close - 0.5,
            "high": close + 1.0,
            "low": close - 1.0,
            "close": close,
            "volume": 1000,
        })
    return result


def test_matching_sources_reconcile_without_selecting_canonical() -> None:
    result = reconcile_historical_sources(
        {"vendor_a": bars([100, 101]), "vendor_b": bars([100, 101])}
    )
    assert result["status"] == "matched"
    assert result["conflict_count"] == 0
    assert result["canonical_source_selected"] is None
    assert result["values_averaged_or_replaced"] is False


def test_price_conflict_is_reported_with_source_values() -> None:
    result = reconcile_historical_sources({"vendor_a": bars([100]), "vendor_b": bars([102])})
    assert result["status"] == "review_required"
    assert result["conflict_count"] == 4
    assert result["conflicts"][0]["source_values"]


def test_missing_timestamp_is_reported() -> None:
    result = reconcile_historical_sources({"vendor_a": bars([100, 101]), "vendor_b": bars([100])})
    assert result["missing_record_count"] == 1
    assert result["status"] == "review_required"


def test_duplicate_timestamp_is_blocking_issue() -> None:
    duplicate = bars([100, 101])
    duplicate[1]["timestamp"] = duplicate[0]["timestamp"]
    result = reconcile_historical_sources({"vendor_a": duplicate, "vendor_b": bars([100])})
    assert "DUPLICATE_TIMESTAMP" in {item["code"] for item in result["issues"]}
    assert result["status"] == "review_required"


def test_tolerance_can_allow_small_numeric_difference() -> None:
    result = reconcile_historical_sources(
        {"vendor_a": bars([100]), "vendor_b": bars([100.001])},
        absolute_tolerance=0.01,
    )
    assert result["status"] == "matched"


def test_invalid_source_count_and_tolerance_are_rejected() -> None:
    with pytest.raises(ValueError, match="at least two"):
        reconcile_historical_sources({"only": bars([100])})
    with pytest.raises(ValueError, match="finite non-negative"):
        reconcile_historical_sources(
            {"a": bars([100]), "b": bars([100])},
            absolute_tolerance=-1,
        )


def test_reconciliation_id_changes_when_conflict_values_change() -> None:
    first = reconcile_historical_sources(
        {"vendor_a": bars([100]), "vendor_b": bars([102])}
    )
    second = reconcile_historical_sources(
        {"vendor_a": bars([100]), "vendor_b": bars([103])}
    )
    assert first["reconciliation_id"] != second["reconciliation_id"]


def test_reconciliation_id_is_independent_of_source_input_order() -> None:
    left = reconcile_historical_sources(
        {"vendor_a": bars([100]), "vendor_b": bars([100])}
    )
    right = reconcile_historical_sources(
        {"vendor_b": bars([100]), "vendor_a": bars([100])}
    )
    assert left["reconciliation_id"] == right["reconciliation_id"]

@pytest.mark.parametrize("source_id", [" vendor_a", "vendor_a ", "  "])
def test_non_canonical_source_identifiers_are_rejected(source_id: str) -> None:
    with pytest.raises(ValueError, match="canonical"):
        reconcile_historical_sources(
            {source_id: bars([100]), "vendor_b": bars([100])}
        )

def test_oversized_integer_tolerance_is_rejected() -> None:
    with pytest.raises(ValueError, match="finite non-negative"):
        reconcile_historical_sources(
            {"vendor_a": bars([100]), "vendor_b": bars([100])},
            absolute_tolerance=10**10000,
        )


def test_oversized_integer_market_value_is_reported_not_raised() -> None:
    oversized = bars([100])
    oversized[0]["close"] = 10**10000
    result = reconcile_historical_sources(
        {"vendor_a": oversized, "vendor_b": bars([100])}
    )
    assert result["status"] == "review_required"
    assert any(
        issue["code"] == "NON_FINITE_VALUE" and issue["field"] == "close"
        for issue in result["issues"]
    )


def test_malformed_numeric_value_is_reported_and_blocks_match() -> None:
    malformed = bars([100])
    malformed[0]["close"] = float("nan")
    result = reconcile_historical_sources(
        {"vendor_a": malformed, "vendor_b": bars([100])}
    )
    assert result["status"] == "review_required"
    assert "NON_FINITE_VALUE" in {item["code"] for item in result["issues"]}
