from datetime import UTC, date, datetime, timedelta

from akhand_arth.contracts import AgentTask, Stance
from akhand_arth.department_orchestrators import DepartmentOrchestratorRegistry
from akhand_arth.department_registry import DEFAULT_DEPARTMENT_REGISTRY
from akhand_arth.department_specialists import research_department_runners
from akhand_arth.fundamental_analysis_domain import FundamentalAnalysisRequest
from akhand_arth.orchestration import AdvisoryOrchestrator

NOW = datetime(2026, 12, 20, 10, 0, tzinfo=UTC)


def bars(count, *, start_offset_minutes, direction=1):
    start = NOW - timedelta(minutes=start_offset_minutes)
    values = []
    for index in range(count):
        close = 100 + direction * index
        values.append(
            {
                "time": (start + timedelta(minutes=index)).isoformat(),
                "open": close - 0.2 * direction,
                "high": close + 0.5,
                "low": close - 0.5,
                "close": close,
                "volume": 2500 if index == count - 1 else 1000,
            }
        )
    return values


def market_payload():
    return {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": "NSE",
        "timeframe": "1m",
        "observed_at": NOW.isoformat(),
        "bars": bars(21, start_offset_minutes=20),
        "breadth": {"advancers": 120, "decliners": 30, "unchanged": 10},
        "sector_relative_strength": [{"sector": "IT", "return_pct": 1.2}],
    }


def technical_payload():
    return {
        "instrument_id": "NSE:NIFTY",
        "symbol": "NIFTY",
        "venue": "NSE",
        "timeframe": "1m",
        "observed_at": NOW.isoformat(),
        "bars": bars(51, start_offset_minutes=50),
    }


def fundamental_payload():
    def period(year, revenue, earnings):
        return {
            "period_end": f"{year}-03-31",
            "revenue": revenue,
            "operating_income": earnings * 1.8,
            "net_income": earnings,
            "total_assets": 1500,
            "total_equity": 900,
            "total_debt": 300,
            "current_assets": 500,
            "current_liabilities": 250,
            "operating_cash_flow": earnings * 1.3,
            "capital_expenditure": 40,
            "diluted_shares": 100,
        }

    return {
        "issuer_id": "INE123",
        "symbol": "EXAMPLE",
        "currency": "INR",
        "data_as_of": "2025-03-31",
        "market_cap": 2000,
        "periods": [period(2024, 800, 80), period(2025, 1000, 100)],
    }


def task(department_id, payload):
    return AgentTask(
        task_id=f"task-{department_id}",
        objective="run a bounded research assessment",
        instrument="NSE:NIFTY",
        context={department_id.replace("-", "_"): payload},
        created_at=NOW,
    )


def test_research_runner_factory_registers_four_concrete_specialists():
    runners = research_department_runners()
    assert set(runners) == {
        "market-intelligence",
        "technical-analysis",
        "fundamental-analysis",
        "quantitative-research",
    }
    registry = DepartmentOrchestratorRegistry(
        {
            department_id: AdvisoryOrchestrator({department_id: runner})
            for department_id, runner in runners.items()
        },
        departments=DEFAULT_DEPARTMENT_REGISTRY,
    )
    assert registry.department_ids == frozenset(runners)
    assert all(
        registry.snapshot()[department_id]["orchestrator_registered"]
        for department_id in runners
    )


def test_market_intelligence_department_runner_returns_advisory_assessment():
    finding = research_department_runners()["market-intelligence"](
        task("market-intelligence", market_payload())
    )
    assert finding.agent_id == "market-intelligence"
    assert finding.stance is Stance.BULLISH
    assert finding.advisory_only is True
    assert finding.evidence


def test_technical_analysis_department_runner_returns_setup_context():
    finding = research_department_runners()["technical-analysis"](
        task("technical-analysis", technical_payload())
    )
    assert finding.agent_id == "technical-analysis"
    assert finding.stance is Stance.BULLISH
    assert "breakout_up_volume_confirmed" in finding.summary
    assert finding.advisory_only is True


def test_fundamental_analysis_department_runner_is_not_a_directional_vote():
    finding = research_department_runners()["fundamental-analysis"](
        task("fundamental-analysis", fundamental_payload())
    )
    assert finding.agent_id == "fundamental-analysis"
    assert finding.stance is Stance.NEUTRAL
    assert "90.0/100" in finding.summary
    assert finding.advisory_only is True


def test_quantitative_research_department_runner_reports_historical_statistics():
    payload = {
        "instrument_id": "NSE:NIFTY",
        "prices": [100, 101, 99, 103, 102, 106, 104],
        "benchmark_prices": [200, 201, 200, 202, 201, 203, 204],
        "periods_per_year": 252,
    }
    finding = research_department_runners()["quantitative-research"](
        task("quantitative-research", payload)
    )
    assert finding.agent_id == "quantitative-research"
    assert finding.stance is Stance.NEUTRAL
    assert "historical return=" in finding.summary
    assert finding.advisory_only is True


def test_orchestrator_reports_missing_domain_payload_as_failed_runner():
    runner = research_department_runners()["fundamental-analysis"]
    result = AdvisoryOrchestrator({"fundamental-analysis": runner}).run(
        AgentTask(task_id="missing", objective="no input", created_at=NOW)
    )
    assert result[0].finding is None
    assert "KeyError" in result[0].error
