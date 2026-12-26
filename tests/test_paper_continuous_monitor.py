from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_continuous_monitor import (
    PaperContinuousMonitor,
    PaperMonitorLimits,
)


def dashboard(
    *,
    drawdown=0.0,
    cash=0.20,
    utilization=0.70,
    risk=True,
    guardian=True,
    reconciled=True,
    alerts=(),
):
    return SimpleNamespace(
        total_equity=100_000.0,
        cash_fraction=cash,
        capital_utilization_fraction=utilization,
        current_drawdown_fraction=drawdown,
        risk_allowed=risk,
        guardian_allowed=guardian,
        accounting_reconciled=reconciled,
        execution_mode="paper_only",
        alerts=alerts,
    )


def test_monitor_persists_health_transitions_and_recovers_after_restart(tmp_path):
    path = tmp_path / "monitor.sqlite"
    monitor = PaperContinuousMonitor(path)
    first = monitor.evaluate(
        dashboard(), monitor_id="check-1",
        observed_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    warning = monitor.evaluate(
        dashboard(drawdown=0.012), monitor_id="check-2",
        observed_at=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )
    blocked = monitor.evaluate(
        dashboard(drawdown=0.016), monitor_id="check-3",
        observed_at=datetime(2026, 12, 26, 12, 0, tzinfo=UTC),
    )
    assert first.status == "HEALTHY"
    assert first.transition == "INITIAL"
    assert warning.status == "WARNING"
    assert warning.transition == "HEALTHY_TO_WARNING"
    assert blocked.status == "BLOCKED"
    assert blocked.transition == "WARNING_TO_BLOCKED"

    reopened = PaperContinuousMonitor(path)
    reports = reopened.list_reports()
    transitions = reopened.list_transitions()
    assert len(reports) == 3
    assert reports[-1].monitor_id == "check-3"
    assert [item["transition"] for item in transitions] == [
        "INITIAL", "HEALTHY_TO_WARNING", "WARNING_TO_BLOCKED"
    ]


def test_monitor_blocks_on_risk_guardian_or_accounting_failure(tmp_path):
    monitor = PaperContinuousMonitor(tmp_path / "monitor.sqlite")
    report = monitor.evaluate(
        dashboard(risk=False, guardian=False, reconciled=False),
        monitor_id="blocked",
        observed_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    assert report.status == "BLOCKED"


def test_monitor_warns_on_cash_and_utilization_thresholds(tmp_path):
    monitor = PaperContinuousMonitor(
        tmp_path / "monitor.sqlite",
        limits=PaperMonitorLimits(
            minimum_cash_fraction=0.15,
            maximum_utilization_fraction=0.80,
        ),
    )
    report = monitor.evaluate(
        dashboard(cash=0.05, utilization=0.95),
        monitor_id="thresholds",
        observed_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    assert report.status == "WARNING"
    assert any("Cash reserve" in item for item in report.alerts)
    assert any("Capital utilization" in item for item in report.alerts)


def test_monitor_rejects_duplicate_ids_naive_time_and_invalid_limits(tmp_path):
    with pytest.raises(ValueError, match="warning drawdown"):
        PaperContinuousMonitor(
            tmp_path / "bad.sqlite",
            limits=PaperMonitorLimits(
                warning_drawdown_fraction=0.02,
                emergency_drawdown_fraction=0.01,
            ),
        )
    monitor = PaperContinuousMonitor(tmp_path / "monitor.sqlite")
    with pytest.raises(ValueError, match="timezone-aware"):
        monitor.evaluate(
            dashboard(), monitor_id="naive",
            observed_at=datetime(2026, 12, 26, 10, 0),
        )
    at = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)
    monitor.evaluate(dashboard(), monitor_id="once", observed_at=at)
    with pytest.raises(ValueError, match="duplicate monitor"):
        monitor.evaluate(dashboard(), monitor_id="once", observed_at=at)


def test_monitor_report_can_be_anchored_in_audit_trail(tmp_path):
    monitor = PaperContinuousMonitor(tmp_path / "monitor.sqlite")
    report = monitor.evaluate(
        dashboard(), monitor_id="audit-check",
        observed_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    audit.record_monitor_report(report)
    assert audit.verify().valid
    assert audit.verify().event_count == 1
