"""Provider-neutral orchestration boundary; agent outputs can never authorize trades."""
from collections.abc import Callable

from .contracts import AgentFinding, AgentTask

AgentRunner = Callable[[AgentTask], AgentFinding]


class AdvisoryOrchestrator:
    def __init__(self, runners: dict[str, AgentRunner]) -> None:
        self._runners = dict(runners)

    def analyze(self, task: AgentTask) -> list[AgentFinding]:
        findings: list[AgentFinding] = []
        for agent_id, runner in self._runners.items():
            finding = runner(task)
            if finding.agent_id != agent_id:
                raise ValueError(f"runner identity mismatch: expected {agent_id}")
            if not finding.advisory_only:
                raise ValueError("agent findings must remain advisory")
            findings.append(finding)
        return findings
