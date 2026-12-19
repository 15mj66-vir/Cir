"""Small, explicit registry; scaling to 500 agents is a later measured milestone."""
from dataclasses import dataclass
from typing import Protocol

from .contracts import AgentFinding, AgentTask


@dataclass(frozen=True)
class AgentDefinition:
    agent_id: str
    role: str
    specialty: str
    enabled: bool = True


class SpecialistAgent(Protocol):
    definition: AgentDefinition

    def analyze(self, task: AgentTask) -> AgentFinding: ...


class AgentRegistry:
    def __init__(self) -> None:
        self._agents: dict[str, AgentDefinition] = {}

    def register(self, definition: AgentDefinition) -> None:
        if definition.agent_id in self._agents:
            raise ValueError(f"duplicate agent id: {definition.agent_id}")
        self._agents[definition.agent_id] = definition

    def get(self, agent_id: str) -> AgentDefinition:
        return self._agents[agent_id]

    def list_enabled(self) -> list[AgentDefinition]:
        return [agent for agent in self._agents.values() if agent.enabled]


def build_initial_registry() -> AgentRegistry:
    registry = AgentRegistry()
    registry.register(AgentDefinition("market-intelligence", "Market Intelligence Analyst", "regime, trend, breadth"))
    registry.register(AgentDefinition("microstructure", "Market Microstructure Analyst", "trades, quotes, depth and liquidity"))
    registry.register(AgentDefinition("risk-review", "Independent Risk Reviewer", "risk, costs and invalidation"))
    return registry
