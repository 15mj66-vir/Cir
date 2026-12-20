from datetime import UTC, datetime

import pytest

from akhand_arth.execution_reconciliation import ExecutionReconciliationReport
from akhand_arth.paper_execution import KillSwitchState
from akhand_arth.recovery_orchestrator import assess_paper_recovery


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=UTC)
GOOD = ExecutionReconciliationReport(
    consistent=True,
    ledger_fill_count=2,
    audited_fill_count=2,
    issues=(),
)


def test_recovery_requires_all_gates_to_pass():
    decision = assess_paper_recovery(
        reconciliation=GOOD,
        kill_switch_state=KillSwitchState.ARMED,
        checkpoint_valid=True,
        operator_approved=True,
        assessed_at=NOW,
    )
    assert decision.may_resume_paper_workflow
    assert decision.reasons == ()


@pytest.mark.parametrize(
    ("reconciliation", "kill_switch", "checkpoint", "approval", "reason"),
    [
        (
            ExecutionReconciliationReport(False, 2, 1, ("missing event",)),
            KillSwitchState.ARMED,
            True,
            True,
            "reconciliation is inconsistent",
        ),
        (GOOD, KillSwitchState.TRIPPED, True, True, "kill switch is not armed"),
        (GOOD, KillSwitchState.ARMED, False, True, "checkpoint is invalid"),
        (GOOD, KillSwitchState.ARMED, True, False, "operator recovery approval"),
    ],
)
def test_recovery_fails_closed_when_any_gate_fails(
    reconciliation, kill_switch, checkpoint, approval, reason
):
    decision = assess_paper_recovery(
        reconciliation=reconciliation,
        kill_switch_state=kill_switch,
        checkpoint_valid=checkpoint,
        operator_approved=approval,
        assessed_at=NOW,
    )
    assert not decision.may_resume_paper_workflow
    assert any(reason in item for item in decision.reasons)


def test_recovery_rejects_naive_assessment_timestamp():
    decision = assess_paper_recovery(
        reconciliation=GOOD,
        kill_switch_state=KillSwitchState.ARMED,
        checkpoint_valid=True,
        operator_approved=True,
        assessed_at=datetime(2026, 12, 20, 12, 0),
    )
    assert not decision.may_resume_paper_workflow
    assert "timezone-aware" in decision.reasons[0]
