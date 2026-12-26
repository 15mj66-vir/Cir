import pytest

from akhand_arth.paper_ci_analyzer import analyze_junit_xml


def test_analyzer_classifies_missing_guardian_fixture_without_weakening_gate():
    xml = """<testsuite tests="2" failures="1" errors="0" skipped="0">
      <testcase classname="tests.test_paper_execution" name="test_fill">
        <failure message="independent Risk Guardian gate has not passed">
          ValueError: independent Risk Guardian gate has not passed
        </failure>
      </testcase>
      <testcase classname="tests.test_paper_execution" name="test_other" />
    </testsuite>"""
    report = analyze_junit_xml(xml)
    assert report.status == "FAIL"
    assert report.total_tests == 2
    assert report.passed == 1
    assert report.failures == 1
    assert report.failure_items[0].category == "STALE_TEST_EVIDENCE"
    assert "keep the production gate mandatory" in (
        report.failure_items[0].suggested_action
    )


def test_analyzer_classifies_ruff_import_and_closure_findings():
    xml = """<testsuite tests="1" failures="1" errors="0" skipped="0">
      <testcase classname="ruff" name="check">
        <failure message="I001 import block and B023 closure binding">
          I001 B023
        </failure>
      </testcase>
    </testsuite>"""
    report = analyze_junit_xml(xml)
    assert report.failure_items[0].category == "LINT"


def test_analyzer_rejects_malformed_xml():
    with pytest.raises(ValueError, match="malformed"):
        analyze_junit_xml("<testsuite>")
