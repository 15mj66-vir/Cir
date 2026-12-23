"""Validated department ownership registry for the Akhand Arth tool catalogue."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class Department:
    department_id: str
    name: str
    mandate: str
    expected_tools: int


@dataclass(frozen=True)
class Tool:
    tool_id: str
    name: str
    department_id: str


class ToolRegistry:
    """Validates ownership and coverage; never equates registration with implementation."""

    def __init__(self, departments: list[dict[str, Any]], tools: list[dict[str, Any]]):
        self.departments = {
            item["id"]: Department(
                item["id"], item["name"], item["mandate"], item["expected_tools"]
            )
            for item in departments
        }
        self.tools = {
            item["tool_id"]: Tool(item["tool_id"], item["name"], item["department_id"])
            for item in tools
        }
        if len(self.tools) != len(tools):
            raise ValueError("duplicate tool IDs are not allowed")
        if len(self.departments) != len(departments):
            raise ValueError("duplicate department IDs are not allowed")
        self.validate()

    def validate(self) -> None:
        expected_ids = {f"T-{number:03d}" for number in range(1, 620)}
        if set(self.tools) != expected_ids:
            raise ValueError("registry must contain every unique ID from T-001 through T-619")
        expected_departments = {f"D{number:02d}" for number in range(1, 21)}
        if set(self.departments) != expected_departments:
            raise ValueError("registry must contain exactly departments D01 through D20")
        counts = Counter(tool.department_id for tool in self.tools.values())
        for department_id, department in self.departments.items():
            if counts[department_id] != department.expected_tools:
                raise ValueError(f"{department_id} tool count does not match its allocation")
        if sum(counts.values()) != 619:
            raise ValueError("every tool must have exactly one primary department")

    def list_tools(self, department_id: str | None = None) -> list[Tool]:
        if department_id is not None and department_id not in self.departments:
            raise KeyError(department_id)
        tools = list(self.tools.values())
        return (
            tools
            if department_id is None
            else [tool for tool in tools if tool.department_id == department_id]
        )

    def summary(self) -> dict[str, Any]:
        counts = Counter(tool.department_id for tool in self.tools.values())
        return {
            "tools": len(self.tools),
            "departments": len(self.departments),
            "counts": dict(sorted(counts.items())),
            "implementation_status": "not_verified",
            "paper_only": True,
        }
