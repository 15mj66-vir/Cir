import unittest
from pathlib import Path

from src.agent_runtime.contracts import AgentTask
from src.agent_runtime.registry import load_registry
from src.agent_runtime.workflow import (
    WORKFLOW_NODES,
    WorkflowPlan,
    build_workflow_plan,
    validate_workflow_plan,
)

ROOT = Path(__file__).resolve().parents[1]
TASK_ID = "12345678-1234-5678-1234-567812345678"


class WorkflowPlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registry = load_registry(ROOT / "config" / "agent_registry.json")

    def test_builds_bounded_governed_plan(self):
        task = AgentTask(
            task_id=TASK_ID,
            objective="Review a paper-trading setup",
            data_snapshot_id="snapshot-2026-12-20-001",
            required_roles=("AAP-001", "AAP-002"),
            mode="paper",
            max_agent_calls=2,
        )
        plan = build_workflow_plan(task, self.registry)
        validate_workflow_plan(plan)
        self.assertEqual(plan.nodes, WORKFLOW_NODES)
        self.assertEqual(plan.selected_agent_ids, ("AAP-001", "AAP-002"))
        self.assertTrue(plan.requires_human_approval)
        self.assertFalse(plan.live_execution_enabled)
        self.assertFalse(plan.broker_order_authority)

    def test_rejects_empty_role_selection(self):
        task = AgentTask(
            task_id=TASK_ID,
            objective="Research",
            data_snapshot_id="snapshot-1",
        )
        with self.assertRaises(ValueError):
            build_workflow_plan(task, self.registry)

    def test_rejects_attempt_to_remove_human_approval(self):
        plan = WorkflowPlan(
            task_id=TASK_ID,
            selected_agent_ids=("AAP-001",),
            max_agent_calls=1,
            requires_human_approval=False,
        )
        with self.assertRaises(ValueError):
            validate_workflow_plan(plan)

    def test_rejects_live_or_broker_authority(self):
        plan = WorkflowPlan(
            task_id=TASK_ID,
            selected_agent_ids=("AAP-001",),
            max_agent_calls=1,
            live_execution_enabled=True,
        )
        with self.assertRaises(ValueError):
            validate_workflow_plan(plan)

    def test_rejects_noncanonical_or_duplicate_roles(self):
        with self.assertRaises(ValueError):
            validate_workflow_plan(
                WorkflowPlan(
                    task_id=TASK_ID,
                    selected_agent_ids=("agent.options.analyst",),
                    max_agent_calls=1,
                )
            )
        with self.assertRaises(ValueError):
            validate_workflow_plan(
                WorkflowPlan(
                    task_id=TASK_ID,
                    selected_agent_ids=("AAP-001", "AAP-001"),
                    max_agent_calls=2,
                )
            )


if __name__ == "__main__":
    unittest.main()
