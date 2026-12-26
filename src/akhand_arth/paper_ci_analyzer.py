"""Classify JUnit XML failures from paper-only CI without changing source code."""
from __future__ import annotations

import argparse
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass(frozen=True)
class PaperCiFailure:
    test_name: str
    category: str
    message: str
    evidence: str
    suggested_action: str


@dataclass(frozen=True)
class PaperCiAnalysis:
    total_tests: int
    failures: int
    errors: int
    skipped: int
    passed: int
    failure_items: tuple[PaperCiFailure, ...]
    status: str


def _classify(test_name: str, evidence: str) -> tuple[str, str]:
    text = (test_name + " " + evidence).lower()
    if any(token in text for token in ("ruff", "i001", "e501", "up012", "b008", "b023")):
        return (
            "LINT",
            "Run Ruff on the named file and fix the reported rule; do not suppress "
            "the rule without documenting why.",
        )
    if "risk guardian gate has not passed" in text:
        return (
            "STALE_TEST_EVIDENCE",
            "Update the test proposal fixture with explicit passing Risk Guardian "
            "evidence; keep the production gate mandatory.",
        )
    if any(token in text for token in ("sqlite", "database is locked", "integrityerror")):
        return (
            "PERSISTENCE",
            "Inspect transaction boundaries, unique constraints and restart recovery "
            "before changing accounting behavior.",
        )
    if any(token in text for token in ("timeout", "timed out")):
        return (
            "TIMEOUT",
            "Reproduce the slow test and inspect blocking I/O or retry loops.",
        )
    if any(token in text for token in ("importerror", "modulenotfounderror")):
        return (
            "IMPORT_OR_PACKAGING",
            "Check package installation, module path and optional dependency groups.",
        )
    if "assertionerror" in text or "assert " in text:
        return (
            "BEHAVIOR_REGRESSION",
            "Compare expected and actual behavior, then add a focused regression test.",
        )
    return (
        "UNCLASSIFIED",
        "Inspect the complete CI traceback and reproduce the named test before editing.",
    )


def analyze_junit_xml(xml_text: str) -> PaperCiAnalysis:
    """Parse pytest JUnit XML and classify each failure/error with evidence."""
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError("JUnit XML is malformed") from exc
    cases = list(root.iter("testcase"))
    failures: list[PaperCiFailure] = []
    errors = 0
    skipped = 0
    for case in cases:
        name = case.attrib.get("name", "unknown")
        classname = case.attrib.get("classname", "")
        test_name = f"{classname}::{name}" if classname else name
        failure_node = case.find("failure")
        error_node = case.find("error")
        skipped_node = case.find("skipped")
        if skipped_node is not None:
            skipped += 1
        node = failure_node if failure_node is not None else error_node
        if node is None:
            continue
        is_error = error_node is not None
        errors += int(is_error)
        message = node.attrib.get("message", "")
        evidence = " ".join(
            item for item in (message, node.text or "") if item
        ).strip()
        category, action = _classify(test_name, evidence)
        failures.append(
            PaperCiFailure(
                test_name=test_name,
                category=category,
                message=message or "CI test failed without a short message",
                evidence=evidence[:2000],
                suggested_action=action,
            )
        )
    failure_count = len(failures) - errors
    declared = root.attrib.get("tests")
    total = int(declared) if declared is not None else len(cases)
    return PaperCiAnalysis(
        total_tests=total,
        failures=failure_count,
        errors=errors,
        skipped=skipped,
        passed=max(total - len(failures) - skipped, 0),
        failure_items=tuple(failures),
        status="PASS" if not failures else "FAIL",
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("junit_xml", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = analyze_junit_xml(args.junit_xml.read_text(encoding="utf-8"))
    rendered = json.dumps(asdict(result), indent=2, sort_keys=True)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
