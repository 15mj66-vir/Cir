from akhand_arth.department_hierarchy import DepartmentHierarchy


def sample():
    return [
        {
            "id": "D01",
            "name": "Data",
            "mandate": "Data systems",
            "subdepartments": [
                {"id": "D01.01", "name": "Feeds", "mandate": "Market feeds"},
                {"id": "D01.02", "name": "Quality", "mandate": "Data quality"},
            ],
        },
        {"id": "D02", "name": "Risk", "mandate": "Risk systems", "subdepartments": []},
    ]


def test_hierarchy_accepts_multiple_subdepartments_and_future_expansion():
    hierarchy = DepartmentHierarchy(sample())
    hierarchy.add_subdepartment("D02", "D02.01", "Position Risk", "Sizing and exposure")
    hierarchy.add_subdepartment("D02", "D02.02", "Portfolio Risk", "Portfolio controls")
    assert hierarchy.summary() == {"main_departments": 2, "subdepartments": 4, "total_units": 6}


def test_subdepartment_parent_is_enforced():
    hierarchy = DepartmentHierarchy(sample())
    try:
        hierarchy.add_subdepartment("D01", "D02.99", "Wrong parent", "Invalid")
    except ValueError as exc:
        assert "does not belong" in str(exc)
    else:
        raise AssertionError("wrong parent must be rejected")


def test_duplicate_subdepartment_is_rejected():
    hierarchy = DepartmentHierarchy(sample())
    try:
        hierarchy.add_subdepartment("D01", "D01.01", "Duplicate", "Invalid")
    except ValueError as exc:
        assert "duplicate" in str(exc)
    else:
        raise AssertionError("duplicate ID must be rejected")
