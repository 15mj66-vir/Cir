"""Load and validate the canonical 500-agent role registry."""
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
    return data

def select_agents(registry: list[dict], department: str, limit: int = 5) -> list[dict]:
    """Return a bounded on-demand cohort; never auto-enable agents."""
    if limit < 1 or limit > 25:
        raise ValueError("Cohort limit must be between 1 and 25")
    return [
        agent for agent in registry
        if agent["department"] == department and agent["activation"] == "on_demand"
    ][:limit]
