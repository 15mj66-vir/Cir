"""Load, validate and select roles from the canonical 500-agent registry.

The registry is descriptive metadata. Selection creates an advisory plan only;
it does not activate agents, call model providers, or place orders.
"""
import json
from pathlib import Path

EXPECTED_AGENTS = 500
EXPECTED_DEPARTMENTS = 20


def load_registry(path: str | Path) -> list[dict]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(data, list):
        raise ValueError("Agent registry must be a JSON array")
    ids = [item.get("id") for item in data]
    if len(data) != EXPECTED_AGENTS:
        raise ValueError(f"Expected {EXPECTED_AGENTS} agents, found {len(data)}")
    if len(set(ids)) != EXPECTED_AGENTS or None in ids:
        raise ValueError("Agent IDs must be present and unique")
    departments = {item.get("department") for item in data}
    if len(departments) != EXPECTED_DEPARTMENTS:
        raise ValueError(f"Expected {EXPECTED_DEPARTMENTS} departments, found {len(departments)}")
    for item in data:
        permissions = item.get("permissions", {})
        if item.get("enabled") is not False:
            raise ValueError(f"{item['id']} must remain disabled by default")
        if permissions.get("broker_order") or permissions.get("live_execution") or permissions.get("risk_override"):
            raise ValueError(f"{item['id']} has prohibited permissions")
        if item.get("activation") != "on_demand":
            raise ValueError(f"{item['id']} must use on-demand activation")
    return data


def select_agents(registry: list[dict], department: str, limit: int = 5) -> list[dict]:
    """Return a bounded on-demand candidate cohort; never auto-enable agents."""
    if limit < 1 or limit > 25:
        raise ValueError("Cohort limit must be between 1 and 25")
    return [
        agent for agent in registry
        if agent["department"] == department and agent["activation"] == "on_demand"
    ][:limit]


def build_dispatch_plan(
    registry: list[dict],
    agent_ids: list[str],
    *,
    max_agent_calls: int = 12,
) -> list[dict]:
    """Resolve an ordered, bounded advisory cohort without granting execution authority."""
    if max_agent_calls < 1 or max_agent_calls > 50:
        raise ValueError("max_agent_calls must be between 1 and 50")
    if len(agent_ids) != len(set(agent_ids)):
        raise ValueError("Duplicate agent IDs are not allowed in one dispatch plan")
    if len(agent_ids) > max_agent_calls:
        raise ValueError("Dispatch plan exceeds max_agent_calls")
    by_id = {agent["id"]: agent for agent in registry}
    missing = [agent_id for agent_id in agent_ids if agent_id not in by_id]
    if missing:
        raise ValueError(f"Unknown agent IDs: {', '.join(missing)}")

    plan = [by_id[agent_id] for agent_id in agent_ids]
    for agent in plan:
        permissions = agent.get("permissions", {})
        if agent.get("enabled") is not False:
            raise ValueError(f"{agent['id']} is not disabled-by-default")
        if permissions.get("broker_order") or permissions.get("live_execution") or permissions.get("risk_override"):
            raise ValueError(f"{agent['id']} has prohibited permissions")
    return plan
