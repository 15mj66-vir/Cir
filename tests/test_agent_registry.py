import unittest
from pathlib import Path

from src.agent_runtime.registry import build_dispatch_plan, load_registry, select_agents

ROOT = Path(__file__).resolve().parents[1]


class RegistryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.agents = load_registry(ROOT / "config" / "agent_registry.json")

    def test_registry_has_500_disabled_roles(self):
        self.assertEqual(len(self.agents), 500)
        self.assertTrue(
            all(a["status"] != "deployed" and a["activation"] == "on_demand" for a in self.agents)
        )

    def test_cohort_is_bounded(self):
        department = self.agents[0]["department"]
        self.assertLessEqual(len(select_agents(self.agents, department, 5)), 5)

    def test_live_permissions_are_absent(self):
        for agent in self.agents:
            self.assertFalse(agent["permissions"]["broker_order"])
            self.assertFalse(agent["permissions"]["live_execution"])
            self.assertFalse(agent["permissions"]["risk_override"])

    def test_dispatch_plan_is_ordered_and_bounded(self):
        chosen = [self.agents[0]["id"], self.agents[1]["id"]]
        plan = build_dispatch_plan(self.agents, chosen, max_agent_calls=2)
        self.assertEqual([a["id"] for a in plan], chosen)

    def test_dispatch_rejects_unknown_duplicate_and_over_budget(self):
        with self.assertRaises(ValueError):
            build_dispatch_plan(self.agents, ["missing-agent"])
        with self.assertRaises(ValueError):
            build_dispatch_plan(self.agents, [self.agents[0]["id"]] * 2)
        with self.assertRaises(ValueError):
            build_dispatch_plan(self.agents, [a["id"] for a in self.agents[:3]], max_agent_calls=2)

    def test_dispatch_never_enables_agent(self):
        plan = build_dispatch_plan(self.agents, [self.agents[0]["id"]])
        self.assertEqual(plan[0]["status"], "enabled_pending_runtime")


if __name__ == "__main__":
    unittest.main()
