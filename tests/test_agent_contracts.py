import unittest
from src.agent_runtime.contracts import AgentTask, AgentResult, validate_task, validate_result


TASK_ID = "12345678-1234-5678-1234-567812345678"


class AgentContractTests(unittest.TestCase):
    def test_valid_task_envelope(self):
        task = AgentTask(
            task_id=TASK_ID, objective="analyze", data_snapshot_id="snapshot-1",
            required_roles=("agent.options.analyst",), mode="paper",
        )
        validate_task(task)

    def test_task_rejects_missing_snapshot_and_over_budget(self):
        with self.assertRaises(ValueError):
            validate_task(AgentTask(task_id=TASK_ID, objective="analyze"))
        with self.assertRaises(ValueError):
            validate_task(AgentTask(
                task_id=TASK_ID, objective="analyze", data_snapshot_id="s1",
                required_roles=("agent.a.x", "agent.a.y"), max_agent_calls=1,
            ))

    def test_valid_result_envelope(self):
        result = AgentResult(
            agent_id="agent.options.analyst", task_id=TASK_ID,
            conclusion="No trade; insufficient confirmation", confidence=0.4,
            input_hash="a" * 64, data_as_of="2026-12-20T00:00:00Z",
        )
        validate_result(result)

    def test_result_rejects_bad_confidence_and_hash(self):
        with self.assertRaises(ValueError):
            validate_result(AgentResult(
                agent_id="agent.options.analyst", task_id=TASK_ID,
                conclusion="bad", confidence=1.1,
            ))
        with self.assertRaises(ValueError):
            validate_result(AgentResult(
                agent_id="agent.options.analyst", task_id=TASK_ID,
                conclusion="bad", confidence=0.5, input_hash="not-a-hash",
            ))


if __name__ == "__main__":
    unittest.main()
