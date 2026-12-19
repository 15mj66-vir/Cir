import unittest
from pathlib import Path
from src.agent_runtime.registry import load_registry, select_agents

ROOT = Path(__file__).resolve().parents[1]

class RegistryTests(unittest.TestCase):
    def test_registry_has_500_disabled_roles(self):
        agents = load_registry(ROOT / "config" / "agent_registry.json")
        self.assertEqual(len(agents), 500)
        self.assertTrue(all(not a["enabled"] for a in agents))

    def test_cohort_is_bounded(self):
        agents = load_registry(ROOT / "config" / "agent_registry.json")
        department = agents[0]["department"]
        self.assertLessEqual(len(select_agents(agents, department, 5)), 5)

    def test_live_permissions_are_absent(self):
        agents = load_registry(ROOT / "config" / "agent_registry.json")
        for agent in agents:
            self.assertFalse(agent["permissions"]["broker_order"])
            self.assertFalse(agent["permissions"]["live_execution"])

if __name__ == "__main__":
    unittest.main()
