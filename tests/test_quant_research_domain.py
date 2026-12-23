import pytest
from pydantic import ValidationError

from akhand_arth.quant_research_domain import (
    QuantResearchRequest,
    assess_quant_research,
)


def request(**changes):
    values = {
        "instrument_id": "NSE:NIFTY",
        "prices": [100, 101, 99, 103, 102, 106, 104],
        "benchmark_prices": [200, 201, 200, 202, 201, 203, 204],
        "periods_per_year": 252,
        "annual_risk_free_rate": 0.05,
    }
    return QuantResearchRequest(**(values | changes))


def test_quant_research_calculates_return_risk_and_drawdown():
    result = assess_quant_research(request())
    assert result.cumulative_return_pct == pytest.approx(4)
    assert result.annualized_volatility_pct > 0
    assert result.annualized_return_pct > 0
    assert result.maximum_drawdown_pct > 0
    assert result.sharpe_ratio is not None
    assert result.average_period_return_pct != 0
    assert result.advisory_only is True


def test_quant_research_calculates_benchmark_correlation_beta_and_alpha():
    result = assess_quant_research(request())
    assert result.benchmark_correlation is not None
    assert -1 <= result.benchmark_correlation <= 1
    assert result.benchmark_beta is not None
    assert result.annualized_alpha_pct is not None


def test_quant_research_without_benchmark_omits_relative_metrics():
    result = assess_quant_research(request(benchmark_prices=None))
    assert result.benchmark_correlation is None
    assert result.benchmark_beta is None
    assert result.annualized_alpha_pct is None


def test_quant_research_zero_volatility_and_zero_downside_are_explicitly_unavailable():
    result = assess_quant_research(
        request(prices=[100, 100, 100, 100], benchmark_prices=[50, 50, 50, 50])
    )
    assert result.sharpe_ratio is None
    assert result.sortino_ratio is not None
    assert result.sortino_ratio < 0  # zero returns are below the positive risk-free hurdle
    assert result.maximum_drawdown_pct == 0
    assert result.benchmark_beta is None
    assert result.benchmark_correlation is None
    assert any("zero" in warning for warning in result.warnings)


def test_quant_research_rejects_misaligned_and_non_positive_prices():
    with pytest.raises(ValidationError, match="equal length"):
        request(benchmark_prices=[100, 101, 102])
    with pytest.raises(ValidationError, match="strictly positive"):
        request(prices=[100, 101, 0])


def test_quant_research_rejects_too_few_observations_and_invalid_annualization():
    with pytest.raises(ValidationError):
        request(prices=[100, 101])
    with pytest.raises(ValidationError):
        request(periods_per_year=0)


def test_quant_research_rejects_unknown_execution_fields():
    payload = request().model_dump()
    payload["broker_order"] = {"side": "buy"}
    with pytest.raises(ValidationError):
        QuantResearchRequest.model_validate(payload)


def test_quant_research_flags_constant_benchmark_but_still_reports_asset_metrics():
    result = assess_quant_research(
        request(benchmark_prices=[200, 200, 200, 200, 200, 200, 200])
    )
    assert result.benchmark_correlation is None
    assert result.benchmark_beta is None
    assert any("benchmark variance is zero" in warning for warning in result.warnings)
