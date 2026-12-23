import pytest

from akhand_arth.tool_registry import ToolRegistry


def fixtures():
    departments = [
        {
            "id": f"D{i:02d}",
            "name": f"Department {i}",
            "mandate": "test",
            "expected_tools": 619 // 20 + (1 if i <= 619 % 20 else 0),
        }
        for i in range(1, 21)
    ]
    tools = []
    tool_number = 1
    for department in departments:
        for _ in range(department["expected_tools"]):
            tools.append(
                {
                    "tool_id": f"T-{tool_number:03d}",
                    "name": f"Tool {tool_number}",
                    "department_id": department["id"],
                }
            )
            tool_number += 1
    return departments, tools


def test_registry_accepts_complete_619_tool_20_department_catalogue():
    departments, tools = fixtures()
    registry = ToolRegistry(departments, tools)
    assert registry.summary()["tools"] == 619
    assert registry.summary()["departments"] == 20
    assert sum(registry.summary()["counts"].values()) == 619


def test_duplicate_tool_id_is_rejected():
    departments, tools = fixtures()
    tools.append(tools[0])
    with pytest.raises(ValueError, match="duplicate tool IDs"):
        ToolRegistry(departments, tools)


def test_missing_tool_id_is_rejected():
    departments, tools = fixtures()
    tools.pop()
    with pytest.raises(ValueError, match="T-001 through T-619"):
        ToolRegistry(departments, tools)


def test_unknown_department_filter_is_rejected():
    departments, tools = fixtures()
    registry = ToolRegistry(departments, tools)
    with pytest.raises(KeyError):
        registry.list_tools("D21")
