import pytest

from akhand_arth.strategy_evidence_aggregation import aggregate_strategy_evidence


def row(run_id, stage, outcome, created_at):
    return {
        "run_id": run_id,
        "stage": stage,
        "outcome": outcome,
        "created_at": created_at,
        "metrics": {"net_expectancy": 1.2},
        "note": "fixture",
    }


def test_aggregates_counts_without_collapsing_stage_boundaries():
    records = [
        row("r1", "backtest", "passed", "2026-01-01T10:00:00+05:30"),
        row("r2", "backtest", "failed", "2026-01-02T10:00:00+05:30"),
        row("r3", "paper_forward", "blocked", "2026-01-03T10:00:00+05:30"),
    ]

    result = aggregate_strategy_evidence(records)

    assert result["total_records"] == 3
    assert result["stage_counts"] == {"backtest": 2, "paper_forward": 1}
    assert result["outcome_counts"] == {"blocked": 1, "failed": 1, "passed": 1}
    assert result["stage_outcomes"]["backtest"] == {"failed": 1, "passed": 1}
    assert result["has_failed_evidence"] is True
    assert result["has_blocked_evidence"] is True
    assert result["promotion_decision"] == "not_provided"


def test_latest_record_uses_utc_instant_and_deterministic_run_id_tiebreak():
    records = [
        row("z-run", "backtest", "failed", "2026-01-01T05:00:00Z"),
        row("a-run", "backtest", "passed", "2026-01-01T10:30:00+05:30"),
    ]

    result = aggregate_strategy_evidence(records)

    assert result["latest_by_stage"]["backtest"]["run_id"] == "z-run"
    assert result["latest_by_stage"]["backtest"]["outcome"] == "failed"


def test_empty_evidence_is_explicit_and_not_promoted():
    result = aggregate_strategy_evidence([])

    assert result["total_records"] == 0
    assert result["stage_counts"] == {}
    assert result["outcome_counts"] == {}
    assert result["latest_by_stage"] == {}
    assert result["promotion_decision"] == "not_provided"


@pytest.mark.parametrize(
    "records, message",
    [
        ([{}], "run_id must be non-empty text"),
        ([row("r1", "unknown", "passed", "2026-01-01T00:00:00Z")],
         "unknown evidence stage"),
        ([row("r1", "backtest", "unknown", "2026-01-01T00:00:00Z")],
         "unknown evidence outcome"),
        ([row("r1", "backtest", "passed", "2026-01-01T00:00:00")],
         "created_at must be timezone-aware"),
        ([row("r1", "backtest", "passed", "not-a-date")],
         "created_at must be timezone-aware"),
    ],
)
def test_rejects_invalid_evidence_records(records, message):
    with pytest.raises(ValueError, match=message):
        aggregate_strategy_evidence(records)


def test_rejects_duplicate_run_ids_to_prevent_double_counting():
    record = row("same-run", "backtest", "passed", "2026-01-01T00:00:00Z")

    with pytest.raises(ValueError, match="duplicate evidence run_id"):
        aggregate_strategy_evidence([record, record])


def test_rejects_non_list_and_non_object_rows():
    with pytest.raises(ValueError, match="records must be a list"):
        aggregate_strategy_evidence(())
    with pytest.raises(ValueError, match="each evidence record must be an object"):
        aggregate_strategy_evidence(["not-a-record"])
