import pytest

from akhand_arth.contracts import AgentFinding
from akhand_arth.coordination import coordinate_findings


def finding(agent_id: str, *, advisory: bool = True) -> AgentFinding:
    valid = AgentFinding(agent_id=agent_id, summary="Evidence-based observation", confidence=0.7)
    # The contract forbids False, so bypass validation to test this second line of defence.
    return valid.model_copy(update={"advisory_only": advisory})


def test_quorum_requires_independent_agents():
    report = coordinate_findings([finding("trend"), finding("risk")])
    assert report.quorum_met is True
    assert report.status == "review_ready"
    assert report.independent_agent_count == 2


def test_duplicate_and_non_advisory_findings_are_rejected():
    report = coordinate_findings(
        [finding("trend"), finding("trend"), finding("unsafe", advisory=False)]
    )
    assert report.quorum_met is False
    assert report.rejected_agent_ids == ("trend", "unsafe")


def test_quorum_configuration_must_be_positive():
    with pytest.raises(ValueError):
        coordinate_findings([], minimum_independent_agents=0)


def test_empty_findings_do_not_create_a_trade_decision():
    report = coordinate_findings([])
    assert report.status == "insufficient_independent_review"
    assert report.accepted_findings == ()
