from datetime import UTC, datetime
from types import SimpleNamespace

import pytest

from akhand_arth.paper_audit import PaperAuditTrail
from akhand_arth.paper_continuous_monitor import (\n    PaperContinuousMonitor,\n    PaperMonitorReport,\n)
from akhand_arth.paper_kill_switch import (
    PaperKillSwitchController,
    PaperPositionRiskInput,
)


def monitor_report(status="BLOCKED", monitor_id="monitor-1"):
    blocked = status == "BLOCKED"
    return PaperMonitorReport(
        monitor_id=monitor_id,
        observed_at_utc="2026-12-26T10:00:00+00:00",
        status=status,
        previous_status=None,
        transition="INITIAL",
        alerts=("test status",) if blocked else (),
        total_equity=100_000.0,
        cash_fraction=0.20,
        capital_utilization_fraction=0.70,
        current_drawdown_fraction=0.02 if blocked else 0.0,
        risk_allowed=not blocked,
        guardian_allowed=not blocked,
        accounting_reconciled=not blocked,
    )


def test_block_latches_and_stop_breach_only_creates_exit_proposal(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    result = controller.evaluate(
        monitor_report(),
        event_id="breach-1",
        positions=(
            PaperPositionRiskInput("p1", "NIFTY", 25, 99.0, 100.0),
            PaperPositionRiskInput("p2", "BANKNIFTY", 15, 110.0, 100.0),
        ),
    )
    assert result.controller_state == "BLOCKED"
    assert not result.new_entries_allowed
    assert len(result.exit_proposals) == 1
    proposal = result.exit_proposals[0]
    assert proposal.position_id == "p1"
    assert proposal.action_status == "PROPOSED_NOT_EXECUTED"
    assert proposal.proposed_reference_price == 100.0
    assert controller.state == "BLOCKED"


def test_recovery_requires_healthy_report_and_explicit_yes(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    controller.evaluate(monitor_report(), event_id="breach")
    denied = controller.recover(
        monitor_report("WARNING", "monitor-2"),
        event_id="recovery-no",
        approval="YES",
    )
    assert denied.controller_state == "BLOCKED"
    no = controller.recover(
        monitor_report("HEALTHY", "monitor-3"),
        event_id="recovery-no-2",
        approval="NO",
    )
    assert no.controller_state == "BLOCKED"
    yes = controller.recover(
        monitor_report("HEALTHY", "monitor-4"),
        event_id="recovery-yes",
        approval="YES",
    )
    assert yes.controller_state == "ARMED"
    assert yes.new_entries_allowed


def test_latch_survives_restart_and_audits_events(tmp_path):
    path = tmp_path / "kill.sqlite"
    audit = PaperAuditTrail(tmp_path / "audit.sqlite")
    controller = PaperKillSwitchController(path, audit_trail=audit)
    controller.evaluate(monitor_report(), event_id="breach", positions=())
    reopened = PaperKillSwitchController(path)
    assert reopened.state == "BLOCKED"
    assert len(reopened.list_events()) == 1
    assert audit.verify().valid
    assert audit.verify().event_count == 1


def test_rejects_invalid_position_inputs_and_approval(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    with pytest.raises(ValueError, match="positive integer"):
        controller.evaluate(
            monitor_report(),
            event_id="bad-position",
            positions=(PaperPositionRiskInput("p1", "NIFTY", 0, 100, 90),),
        )
    with pytest.raises(ValueError, match="explicit YES or NO"):
        controller.recover(
            monitor_report("HEALTHY"),
            event_id="bad-approval",
            approval="MAYBE",
        )


def test_non_blocking_monitor_does_not_clear_existing_latch(tmp_path):
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    controller.evaluate(monitor_report(), event_id="breach")
    result = controller.evaluate(
        monitor_report("HEALTHY", "healthy-again"),
        event_id="healthy-observation",
    )
    assert result.controller_state == "BLOCKED"
    assert not result.new_entries_allowed


def test_real_monitor_report_integration(tmp_path):
    monitor = PaperContinuousMonitor(tmp_path / "monitor.sqlite")
    report = monitor.evaluate(
        SimpleNamespace(
            total_equity=100_000.0,
            cash_fraction=0.20,
            capital_utilization_fraction=0.70,
            current_drawdown_fraction=0.02,
            risk_allowed=True,
            guardian_allowed=True,
            accounting_reconciled=True,
            execution_mode="paper_only",
            alerts=(),
        ),
        monitor_id="breach",
        observed_at=datetime(2026, 12, 26, 10, 0, tzinfo=UTC),
    )
    controller = PaperKillSwitchController(tmp_path / "kill.sqlite")
    result = controller.evaluate(report, event_id="real-monitor-breach")
    assert result.controller_state == "BLOCKED"
