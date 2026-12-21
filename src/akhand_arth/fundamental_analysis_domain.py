"""Fundamental-analysis features from normalized issuer financial statements.

All inputs are supplied financial data. This module does not fetch filings,
validate accounting restatements, or infer fair value from missing inputs.
"""
from __future__ import annotations

from datetime import date
from itertools import pairwise

from pydantic import Field, model_validator

from .contracts import Contract


class FinancialPeriod(Contract):
    period_end: date
    revenue: float = Field(ge=0)
    operating_income: float
    net_income: float
    total_assets: float = Field(gt=0)
    total_equity: float
    total_debt: float = Field(ge=0)
    current_assets: float = Field(ge=0)
    current_liabilities: float = Field(ge=0)
    operating_cash_flow: float
    capital_expenditure: float = Field(ge=0)
    diluted_shares: float = Field(gt=0)

    @model_validator(mode="after")
    def financial_values_are_coherent(self) -> FinancialPeriod:
        if self.total_equity > self.total_assets:
            raise ValueError("total_equity cannot exceed total_assets")
        if self.current_assets > self.total_assets:
            raise ValueError("current_assets cannot exceed total_assets")
        # Payables and provisions are liabilities but not debt, so compare with assets - equity.
        if self.current_liabilities > self.total_assets - self.total_equity:
            raise ValueError("current_liabilities cannot exceed total liabilities")
        return self


class FundamentalAnalysisRequest(Contract):
    issuer_id: str = Field(min_length=1, max_length=100)
    symbol: str = Field(min_length=1, max_length=40)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    periods: list[FinancialPeriod] = Field(min_length=2, max_length=20)
    market_cap: float | None = Field(default=None, gt=0)
    source_refs: list[str] = Field(default_factory=list, max_length=50)
    data_as_of: date

    @model_validator(mode="after")
    def periods_are_ordered(self) -> FundamentalAnalysisRequest:
        if any(later.period_end <= earlier.period_end for earlier, later in pairwise(self.periods)):
            raise ValueError("financial periods must be strictly increasing")
        if self.periods[-1].period_end > self.data_as_of:
            raise ValueError("financial period cannot be later than data_as_of")
        return self


class FundamentalAnalysisAssessment(Contract):
    issuer_id: str
    symbol: str
    currency: str
    latest_period_end: date
    revenue_growth_pct: float | None
    net_income_growth_pct: float | None
    operating_margin_pct: float | None
    net_margin_pct: float | None
    return_on_assets_pct: float | None
    return_on_equity_pct: float | None
    debt_to_equity: float | None
    current_ratio: float | None
    operating_cash_flow_to_net_income: float | None
    free_cash_flow: float
    free_cash_flow_margin_pct: float | None
    earnings_per_share: float
    price_to_earnings: float | None
    price_to_sales: float | None
    quality_score: float = Field(ge=0, le=100)
    quality_label: str
    warnings: list[str] = Field(default_factory=list)
    limitations: list[str] = Field(default_factory=list)
    source_refs: list[str]
    advisory_only: bool = True


def _growth(current: float, previous: float) -> float | None:
    if previous == 0:
        return None
    return (current / abs(previous) - 1.0) * 100 if previous > 0 else None


def assess_fundamentals(request: FundamentalAnalysisRequest) -> FundamentalAnalysisAssessment:
    """Calculate profitability, leverage, liquidity, cash conversion and supplied-mcap multiples."""
    latest = request.periods[-1]
    previous = request.periods[-2]
    warnings: list[str] = []
    limitations = [
        "Financial inputs are caller-supplied and are not independently reconciled to filings.",
        "No fair value or investment recommendation is calculated.",
    ]

    operating_margin = latest.operating_income / latest.revenue * 100 if latest.revenue else None
    net_margin = latest.net_income / latest.revenue * 100 if latest.revenue else None
    roa = latest.net_income / latest.total_assets * 100
    roe = latest.net_income / latest.total_equity * 100 if latest.total_equity > 0 else None
    debt_equity = latest.total_debt / latest.total_equity if latest.total_equity > 0 else None
    current_ratio = (
        latest.current_assets / latest.current_liabilities
        if latest.current_liabilities > 0
        else None
    )
    cash_conversion = (
        latest.operating_cash_flow / latest.net_income
        if latest.net_income > 0
        else None
    )
    free_cash_flow = latest.operating_cash_flow - latest.capital_expenditure
    fcf_margin = free_cash_flow / latest.revenue * 100 if latest.revenue else None
    eps = latest.net_income / latest.diluted_shares
    pe = (
        request.market_cap / latest.net_income
        if latest.net_income > 0 and request.market_cap
        else None
    )
    ps = request.market_cap / latest.revenue if latest.revenue > 0 and request.market_cap else None

    revenue_growth = _growth(latest.revenue, previous.revenue)
    earnings_growth = _growth(latest.net_income, previous.net_income)
    if revenue_growth is None:
        warnings.append("revenue growth unavailable because prior-period revenue is zero")
    if earnings_growth is None:
        warnings.append("net income growth unavailable or prior-period earnings were non-positive")
    if latest.total_equity <= 0:
        warnings.append("non-positive equity makes ROE and debt-to-equity unavailable")
    if latest.current_liabilities == 0:
        warnings.append("current ratio unavailable because current liabilities are zero")
    if latest.net_income <= 0:
        warnings.append("positive-earnings cash conversion and P/E are unavailable")
    if free_cash_flow < 0:
        warnings.append("free cash flow is negative")
    if latest.operating_cash_flow < 0:
        warnings.append("operating cash flow is negative")
    if latest.total_debt > latest.total_assets:
        warnings.append("total debt exceeds total assets")

    components = [
        (revenue_growth is not None and revenue_growth > 0, 15),
        (operating_margin is not None and operating_margin > 15, 15),
        (net_margin is not None and net_margin > 8, 15),
        (roa > 5, 10),
        (roe is not None and roe > 12, 10),
        (debt_equity is not None and debt_equity < 1, 10),
        (current_ratio is not None and current_ratio >= 1.2, 10),
        (free_cash_flow > 0, 10),
        (cash_conversion is not None and cash_conversion >= 0.8, 5),
    ]
    score = float(sum(points for passed, points in components if passed))
    label = "strong" if score >= 75 else "balanced" if score >= 50 else "weak"
    return FundamentalAnalysisAssessment(
        issuer_id=request.issuer_id,
        symbol=request.symbol,
        currency=request.currency,
        latest_period_end=latest.period_end,
        revenue_growth_pct=revenue_growth,
        net_income_growth_pct=earnings_growth,
        operating_margin_pct=operating_margin,
        net_margin_pct=net_margin,
        return_on_assets_pct=roa,
        return_on_equity_pct=roe,
        debt_to_equity=debt_equity,
        current_ratio=current_ratio,
        operating_cash_flow_to_net_income=cash_conversion,
        free_cash_flow=free_cash_flow,
        free_cash_flow_margin_pct=fcf_margin,
        earnings_per_share=eps,
        price_to_earnings=pe,
        price_to_sales=ps,
        quality_score=score,
        quality_label=label,
        warnings=warnings,
        limitations=limitations,
        source_refs=request.source_refs,
    )
