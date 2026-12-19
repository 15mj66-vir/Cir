from datetime import date

import pytest
from pydantic import ValidationError

from akhand_arth.fundamental_analysis_domain import (
    FinancialPeriod,
    FundamentalAnalysisRequest,
    assess_fundamentals,
)


def period(
    year,
    *,
    revenue=1000,
    operating_income=180,
    net_income=100,
    total_assets=1500,
    total_equity=900,
    total_debt=300,
    current_assets=500,
    current_liabilities=250,
    operating_cash_flow=130,
    capital_expenditure=40,
    diluted_shares=100,
):
    return FinancialPeriod(
        period_end=date(year, 3, 31),
        revenue=revenue,
        operating_income=operating_income,
        net_income=net_income,
        total_assets=total_assets,
        total_equity=total_equity,
        total_debt=total_debt,
        current_assets=current_assets,
        current_liabilities=current_liabilities,
        operating_cash_flow=operating_cash_flow,
        capital_expenditure=capital_expenditure,
        diluted_shares=diluted_shares,
    )


def request(**changes):
    values = {
        "issuer_id": "INE123",
        "symbol": "EXAMPLE",
        "currency": "INR",
        "periods": [
            period(2024, revenue=800, net_income=80),
            period(2025),
        ],
        "market_cap": 2000,
        "data_as_of": date(2025, 3, 31),
        "source_refs": ["annual-report:2025"],
    }
    return FundamentalAnalysisRequest(**(values | changes))


def test_fundamental_analysis_calculates_profitability_cashflow_and_valuation():
    result = assess_fundamentals(request())
    assert result.revenue_growth_pct == pytest.approx(25)
    assert result.net_income_growth_pct == pytest.approx(25)
    assert result.operating_margin_pct == pytest.approx(18)
    assert result.net_margin_pct == pytest.approx(10)
    assert result.return_on_assets_pct == pytest.approx(100 / 1500 * 100)
    assert result.return_on_equity_pct == pytest.approx(100 / 900 * 100)
    assert result.debt_to_equity == pytest.approx(1 / 3)
    assert result.current_ratio == pytest.approx(2)
    assert result.operating_cash_flow_to_net_income == pytest.approx(1.3)
    assert result.free_cash_flow == pytest.approx(90)
    assert result.earnings_per_share == pytest.approx(1)
    assert result.price_to_earnings == pytest.approx(20)
    assert result.price_to_sales == pytest.approx(2)
    assert result.quality_score == 100
    assert result.quality_label == "strong"
    assert result.advisory_only is True


def test_fundamental_analysis_handles_loss_making_issuer_without_invalid_multiples():
    periods = [
        period(2024, revenue=800, net_income=-30, operating_income=-10),
        period(2025, revenue=900, net_income=-20, operating_income=-5),
    ]
    result = assess_fundamentals(request(periods=periods, market_cap=1500))
    assert result.price_to_earnings is None
    assert result.operating_cash_flow_to_net_income is None
    assert result.net_income_growth_pct is None
    assert "positive-earnings cash conversion and P/E are unavailable" in result.warnings


def test_fundamental_analysis_handles_zero_equity_and_current_liabilities():
    latest = period(2025, total_equity=0, current_liabilities=0)
    result = assess_fundamentals(
        request(periods=[period(2024), latest], market_cap=None)
    )
    assert result.return_on_equity_pct is None
    assert result.debt_to_equity is None
    assert result.current_ratio is None
    assert result.price_to_earnings is None
    assert result.price_to_sales is None


def test_fundamental_analysis_flags_negative_free_cash_flow_and_operating_cashflow():
    latest = period(2025, operating_cash_flow=-10, capital_expenditure=40)
    result = assess_fundamentals(request(periods=[period(2024), latest]))
    assert result.free_cash_flow == -50
    assert "free cash flow is negative" in result.warnings
    assert "operating cash flow is negative" in result.warnings


def test_fundamental_analysis_rejects_non_increasing_periods_and_future_data():
    with pytest.raises(ValidationError, match="strictly increasing"):
        request(periods=[period(2025), period(2024)])
    with pytest.raises(ValidationError, match="later than data_as_of"):
        request(data_as_of=date(2024, 12, 31))


def test_financial_period_rejects_incoherent_balance_sheet():
    with pytest.raises(ValidationError, match="cannot exceed total_assets"):
        period(2025, total_equity=1600)
    with pytest.raises(ValidationError, match="cannot exceed total liabilities"):
        period(2025, total_debt=100, total_equity=900, current_liabilities=1100)


def test_fundamental_request_rejects_unknown_execution_fields():
    payload = request().model_dump()
    payload["broker_order"] = {"side": "buy"}
    with pytest.raises(ValidationError):
        FundamentalAnalysisRequest.model_validate(payload)


def test_fundamental_analysis_reports_missing_growth_and_zero_revenue():
    periods = [
        period(2024, revenue=0, net_income=0),
        period(2025, revenue=0, net_income=0),
    ]
    result = assess_fundamentals(request(periods=periods, market_cap=100))
    assert result.revenue_growth_pct is None
    assert result.net_margin_pct is None
    assert result.free_cash_flow_margin_pct is None
    assert result.price_to_sales is None
    assert any("revenue growth unavailable" in item for item in result.warnings)
