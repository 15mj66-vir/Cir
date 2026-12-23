"""Agent definitions: the 500-role catalogue and the small cohort that really runs."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from .contracts import AgentFinding, AgentTask

FORBIDDEN = ("risk_override", "broker_api_connect", "broker_order", "live_execution")


@dataclass(frozen=True)
class AgentDefinition:
    agent_id: str
    role: str
    specialty: str
    enabled: bool = True  # runtime worker is deployed and enabled
    department: str = ""
    catalogue_enabled: bool = False  # role definition is approved for on-demand scheduling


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

    def list_all(self) -> list[AgentDefinition]:
        return list(self._agents.values())

    def list_enabled(self) -> list[AgentDefinition]:
        return [agent for agent in self._agents.values() if agent.enabled]

    def cohort(self, department: str, limit: int = 5) -> list[AgentDefinition]:
        """A bounded selection of roles; it does not enable them."""
        if not 1 <= limit <= 25:
            raise ValueError("cohort limit must be between 1 and 25")
        return [a for a in self._agents.values() if a.department == department][:limit]


def build_initial_registry() -> AgentRegistry:
    """The three roles that have working code in `agents.py`."""
    registry = AgentRegistry()
    for agent_id, role, specialty in (
        ("market-intelligence", "Market Intelligence Analyst", "regime, trend, breadth"),
        ("microstructure", "Market Microstructure Analyst", "trades, quotes, depth and liquidity"),
        ("risk-review", "Independent Risk Reviewer", "risk, costs and invalidation"),
    ):
        registry.register(AgentDefinition(agent_id, role, specialty))
    return registry


def load_catalogue(path: str | Path, agents: int = 500, per_department: int = 25) -> AgentRegistry:
    """Load enabled role definitions as non-deployed runtime candidates.

    Catalogue enablement and worker deployment are separate states. The 500 role
    definitions may be selected for on-demand planning, but none is runtime-enabled
    until its manifest passes the independent evidence gate.
    """
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if len(data) != agents:
        raise ValueError(f"expected {agents} roles, found {len(data)}")
    registry = AgentRegistry()
    for item in data:
        if item["enabled"] is not True:
            raise ValueError(f"{item['id']} must be enabled in the role catalogue")
        if any(item["permissions"].get(p) is not False for p in FORBIDDEN):
            raise ValueError(f"{item['id']} has prohibited or unstated permissions")
        expected_paper_permission = item["id"] == "AAP-321"
        if item["permissions"].get("paper_order") is not expected_paper_permission:
            raise ValueError("paper_order is reserved for AAP-321")
        registry.register(
            AgentDefinition(
                agent_id=item["id"],
                role=item["name"],
                specialty=item["role"],
                enabled=False,
                department=item["department"],
                catalogue_enabled=True,
            )
        )
    sizes = Counter(a.department for a in registry.list_all())
    if set(sizes.values()) != {per_department}:
        raise ValueError("departments are not the expected size")
    return registry


# Only these departments currently have deterministic, tested worker handlers.
# The remaining catalogue departments are deliberately marked as not deployed.
RUNTIME_DEPARTMENT_ROUTES = {
    "Market Intelligence": "market-intelligence",
    "Quantitative Research": "quant-research",
    "Risk Management": "risk-guardian",
}


def department_runtime_route(department: str) -> dict[str, str | bool | None]:
    """Describe the implemented route without activating a catalogue role."""
    handler_id = RUNTIME_DEPARTMENT_ROUTES.get(department)
    return {
        "department": department,
        "handler_id": handler_id,
        "implemented": handler_id is not None,
        "status": "implemented_advisory_worker" if handler_id else "catalogue_only",
        "execution_authorized": False,
        "paper_only": True,
    }
