"""Safe, deterministic loader and selector for the advisory agent role catalogue.

This module does not call model providers or place orders. It only validates role
metadata and builds a bounded dispatch plan for a higher-level runtime.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable


REQUIRED_COLUMNS = {
    "agent_id", "family_id", "family_name", "role_id", "role_name",
    "mission", "execution_tier", "live_order_permission", "requires_fresh_data",
}


class RegistryError(ValueError):
    """Raised when the agent registry violates its safety or integrity contract."""


@dataclass(frozen=True)
class AgentRole:
    agent_id: str
    family_id: str
    family_name: str
    role_id: str
    role_name: str
    mission: str
    execution_tier: str
    live_order_permission: bool
    requires_fresh_data: bool


def load_registry(path: str | Path, *, expected_count: int | None = 500) -> dict[str, AgentRole]:
    """Load and validate the CSV registry; fail closed on malformed or unsafe rows."""
    with Path(path).open("r", encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or ())
        missing = REQUIRED_COLUMNS - columns
        if missing:
            raise RegistryError(f"Missing registry columns: {', '.join(sorted(missing))}")

        roles: dict[str, AgentRole] = {}
        for line_number, row in enumerate(reader, start=2):
            agent_id = (row.get("agent_id") or "").strip()
            if not agent_id or agent_id in roles:
                raise RegistryError(f"Missing or duplicate agent_id at line {line_number}")
            if row.get("live_order_permission", "").strip().lower() != "false":
                raise RegistryError(f"Unsafe live-order permission at line {line_number}")
            if row.get("requires_fresh_data", "").strip().lower() not in {"true", "false"}:
                raise RegistryError(f"Invalid requires_fresh_data at line {line_number}")
            if not agent_id.startswith("agent.") or len(agent_id.split(".")) != 3:
                raise RegistryError(f"Invalid agent_id format at line {line_number}")

            roles[agent_id] = AgentRole(
                agent_id=agent_id,
                family_id=row["family_id"].strip(),
                family_name=row["family_name"].strip(),
                role_id=row["role_id"].strip(),
                role_name=row["role_name"].strip(),
                mission=row["mission"].strip(),
                execution_tier=row["execution_tier"].strip(),
                live_order_permission=False,
                requires_fresh_data=row["requires_fresh_data"].strip().lower() == "true",
            )

    if expected_count is not None and len(roles) != expected_count:
        raise RegistryError(f"Expected {expected_count} roles, found {len(roles)}")
    return roles


def build_dispatch_plan(
    registry: dict[str, AgentRole],
    required_roles: Iterable[str],
    *,
    max_agent_calls: int = 12,
) -> tuple[AgentRole, ...]:
    """Resolve requested role IDs in order, rejecting unknown or over-budget plans."""
    if max_agent_calls < 1:
        raise ValueError("max_agent_calls must be at least 1")
    requested = tuple(required_roles)
    if len(requested) != len(set(requested)):
        raise RegistryError("Duplicate role requested")
    if len(requested) > max_agent_calls:
        raise RegistryError("Dispatch plan exceeds max_agent_calls")
    missing = [agent_id for agent_id in requested if agent_id not in registry]
    if missing:
        raise RegistryError(f"Unknown agent roles: {', '.join(missing)}")
    plan = tuple(registry[agent_id] for agent_id in requested)
    if any(role.live_order_permission for role in plan):
        raise RegistryError("Agent role with live-order permission is forbidden")
    return plan
