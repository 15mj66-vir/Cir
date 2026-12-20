"""Extensible hierarchical department registry (no fixed subdepartment ceiling)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Subdepartment:
    subdepartment_id: str
    parent_department_id: str
    name: str
    mandate: str


@dataclass(frozen=True)
class DepartmentNode:
    department_id: str
    name: str
    mandate: str


class DepartmentHierarchy:
    """Loads any number of subdepartments while preserving stable parent IDs."""

    def __init__(self, records: list[dict[str, Any]]):
        self.departments: dict[str, DepartmentNode] = {}
        self.subdepartments: dict[str, Subdepartment] = {}
        for record in records:
            department_id = record["id"]
            if department_id in self.departments:
                raise ValueError(f"duplicate department ID: {department_id}")
            self.departments[department_id] = DepartmentNode(
                department_id, record["name"], record["mandate"]
            )
            for child in record.get("subdepartments", []):
                child_id = child["id"]
                if child_id in self.subdepartments:
                    raise ValueError(f"duplicate subdepartment ID: {child_id}")
                if not child_id.startswith(department_id + "."):
                    raise ValueError(f"{child_id} does not belong to {department_id}")
                self.subdepartments[child_id] = Subdepartment(
                    child_id, department_id, child["name"], child["mandate"]
                )
        if not self.departments:
            raise ValueError("at least one department is required")

    @classmethod
    def from_json(cls, path: str | Path) -> DepartmentHierarchy:
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def add_subdepartment(self, parent_id: str, child_id: str, name: str, mandate: str) -> None:
        if parent_id not in self.departments:
            raise KeyError(parent_id)
        if child_id in self.subdepartments:
            raise ValueError(f"duplicate subdepartment ID: {child_id}")
        if not child_id.startswith(parent_id + "."):
            raise ValueError(f"{child_id} does not belong to {parent_id}")
        self.subdepartments[child_id] = Subdepartment(child_id, parent_id, name, mandate)

    def children(self, parent_id: str) -> list[Subdepartment]:
        if parent_id not in self.departments:
            raise KeyError(parent_id)
        return [
            item
            for item in self.subdepartments.values()
            if item.parent_department_id == parent_id
        ]

    def summary(self) -> dict[str, int]:
        return {
            "main_departments": len(self.departments),
            "subdepartments": len(self.subdepartments),
            "total_units": len(self.departments) + len(self.subdepartments),
        }
