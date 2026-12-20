import unittest

from src.agent_runtime.contracts import AgentResult, AgentTask, validate_result, validate_task

TASK_ID = "12345678-1234-5678-1234-567812345678"


class AgentContractTests(unittest.TestCase):
    def test_valid_task_envelope(self):
        task = AgentTask(
            task_id=TASK_ID,
            objective="analyze",
            data_snapshot_id="snapshot-1",
            required_roles=("AAP-125",),
            mode="paper",
        )
        validate_task(task)

    def test_task_rejects_missing_snapshot_and_over_budget(self):
        with self.assertRaises(ValueError):
            validate_task(AgentTask(task_id=TASK_ID, objective="analyze"))
        with self.assertRaises(ValueError):
            validate_task(
                AgentTask(
                    task_id=TASK_ID,
                    objective="analyze",
                    data_snapshot_id="s1",
                    required_roles=("AAP-001", "AAP-002"),
                    max_agent_calls=1,
                )
            )

    def test_valid_result_envelope(self):
        result = AgentResult(
            agent_id="AAP-125",
            task_id=TASK_ID,
            conclusion="No trade; insufficient confirmation",
            confidence=0.4,
            input_hash="a" * 64,
            data_as_of="2026-12-20T00:00:00Z",
            created_at="2026-12-20T00:01:00Z",
        )
        validate_result(result)

    def test_task_rejects_noncanonical_role_id_and_invalid_market(self):
        with self.assertRaises(ValueError):
            validate_task(
                AgentTask(
                    task_id=TASK_ID,
                    objective="analyze",
                    data_snapshot_id="s1",
                    required_roles=("agent.options.analyst",),
                )
            )
        with self.assertRaises(ValueError):
            validate_task(
                AgentTask(
                    task_id=TASK_ID,
                    objective="analyze",
                    data_snapshot_id="s1",
                    market="UNKNOWN",
                )
            )

    def test_contracts_reject_agent_ids_outside_canonical_registry(self):
        with self.assertRaises(ValueError):
            validate_task(
                AgentTask(
                    task_id=TASK_ID,
                    objective="analyze",
                    data_snapshot_id="s1",
                    required_roles=("AAP-501",),
                )
            )
        with self.assertRaises(ValueError):
            validate_result(
                AgentResult(
                    agent_id="AAP-501",
                    task_id=TASK_ID,
                    conclusion="No trade",
                    confidence=0.5,
                    data_as_of="2026-12-20T00:00:00Z",
                    created_at="2026-12-20T00:01:00Z",
                )
            )

    def test_result_requires_timezone_aware_timestamps(self):
        with self.assertRaises(ValueError):
            validate_result(
                AgentResult(
                    agent_id="AAP-125",
                    task_id=TASK_ID,
                    conclusion="No trade",
                    confidence=0.5,
                    data_as_of="2026-12-20T00:00:00",
                    created_at="2026-12-20T00:01:00Z",
                )
            )

    def test_result_rejects_bad_confidence_and_hash(self):
        with self.assertRaises(ValueError):
            validate_result(
                AgentResult(
                    agent_id="AAP-125",
                    task_id=TASK_ID,
                    conclusion="bad",
                    confidence=1.1,
                    data_as_of="2026-12-20T00:00:00Z",
                    created_at="2026-12-20T00:01:00Z",
                )
            )
        with self.assertRaises(ValueError):
            validate_result(
                AgentResult(
                    agent_id="agent.options.analyst",
                    task_id=TASK_ID,
                    conclusion="bad",
                    confidence=0.5,
                    input_hash="not-a-hash",
                    data_as_of="2026-12-20T00:00:00Z",
                    created_at="2026-12-20T00:01:00Z",
                )
            )


if __name__ == "__main__":
    unittest.main()
