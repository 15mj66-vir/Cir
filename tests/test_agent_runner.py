import unittest
from pathlib import Path

from src.agent_runtime.workflow import WorkflowPlan
from src.agent_runtime.runner import WorkflowHandlers, run_workflow


TASK_ID = "12345678-1234-5678-1234-567812345678"


def plan(mode="paper"):
    return WorkflowPlan(
        task_id=TASK_ID,
        selected_agent_ids=("AAP-001", "AAP-002"),
        max_agent_calls=2,
        execution_mode=mode,
    )


class WorkflowRunnerTests(unittest.TestCase):
    def handlers(self, *, approved=True, risk_allowed=True, review_passed=True, execution_ok=True):
        calls = []
        def evidence(state):
            calls.append("evidence")
            return {"ok": True, "items": [{"claim": "sample", "source": "snapshot-1"}]}
        def review(state):
            calls.append("review")
            return {"passed": review_passed, "reviewer": "independent"}
        def risk(state):
            calls.append("risk")
            return {"allowed": risk_allowed, "policy": "risk-v1"}
        def approval(state):
            calls.append("approval")
            return approved
        def execute(state):
            calls.append("execute")
            return {"ok": execution_ok, "mode": "paper"}
        def audit(state):
            calls.append("audit")
            return {"ok": True}
        return WorkflowHandlers(evidence, review, risk, approval, execute, audit), calls

    def test_paper_path_requires_all_gates(self):
        handlers, calls = self.handlers()
        state = run_workflow(plan(), handlers)
        self.assertEqual(state.status, "completed")
        self.assertEqual(state.approval, "approved")
        self.assertIn("execute", calls)
        self.assertEqual(calls.count("audit"), 1)

    def test_user_rejection_skips_execution(self):
        handlers, calls = self.handlers(approved=False)
        state = run_workflow(plan(), handlers)
        self.assertEqual(state.status, "approval_rejected")
        self.assertNotIn("execute", calls)

    def test_risk_denial_fails_closed_and_skips_approval(self):
        handlers, calls = self.handlers(risk_allowed=False)
        with self.assertRaises(RuntimeError):
            run_workflow(plan(), handlers)
        self.assertNotIn("approval", calls)
        self.assertNotIn("execute", calls)

    def test_review_failure_skips_risk_and_execution(self):
        handlers, calls = self.handlers(review_passed=False)
        with self.assertRaises(RuntimeError):
            run_workflow(plan(), handlers)
        self.assertNotIn("risk", calls)
        self.assertNotIn("execute", calls)

    def test_execution_failure_fails_closed(self):
        handlers, calls = self.handlers(execution_ok=False)
        with self.assertRaises(RuntimeError):
            run_workflow(plan(), handlers)
        self.assertIn("audit", calls)

    def test_research_path_never_asks_approval_or_executes(self):
        handlers, calls = self.handlers()
        state = run_workflow(plan("research"), handlers)
        self.assertEqual(state.status, "completed")
        self.assertNotIn("approval", calls)
        self.assertNotIn("execute", calls)


if __name__ == "__main__":
    unittest.main()
