import pytest

from akhand_arth.strategy_robustness import summarize_walk_forward_robustness


def fold(fold_id, start, end, returns):
    return {
        "fold_id": fold_id,
        "test_start": start,
        "test_end": end,
        "net_returns": returns,
    }


def test_summarizes_fold_consistency_and_preserves_each_fold():
    folds = [
        fold("f1", "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", [0.02, 0.01]),
        fold("f2", "2026-02-02T00:00:00Z", "2026-03-01T00:00:00Z", [-0.01, 0.005]),
        fold("f3", "2026-03-02T00:00:00Z", "2026-04-01T00:00:00Z", [0.01, 0.02]),
    ]

    result = summarize_walk_forward_robustness(folds)

    assert result["fold_count"] == 3
    assert result["positive_cumulative_return_fold_fraction"] == pytest.approx(2 / 3)
    assert result["median_fold_cumulative_return"] == pytest.approx(0.0302)
    assert result["worst_fold_cumulative_return"] == pytest.approx(0.99 * 1.005 - 1.0)
    assert result["best_fold_cumulative_return"] == pytest.approx(1.01 * 1.02 - 1.0)
    assert [item["fold_id"] for item in result["folds"]] == ["f1", "f2", "f3"]
    assert result["promotion_decision"] == "not_provided"


def test_allows_embargo_gaps_and_single_fold_without_fake_dispersion():
    result = summarize_walk_forward_robustness(
        [fold("f1", "2026-01-01T00:00:00Z", "2026-01-10T00:00:00Z", [0.01])]
    )

    assert result["fold_count"] == 1
    assert result["fold_return_dispersion_sample_std"] is None
    assert result["positive_cumulative_return_fold_fraction"] == 1.0


@pytest.mark.parametrize(
    "folds, message",
    [
        ([], "at least one walk-forward fold"),
        ([{}], "fold_id must be non-empty text"),
        ([fold("f1", "2026-01-01T00:00:00", "2026-01-02T00:00:00Z", [0.01])],
         "test_start must be timezone-aware"),
        ([fold("f1", "2026-01-02T00:00:00Z", "2026-01-01T00:00:00Z", [0.01])],
         "test_end must be after test_start"),
        (
            [
                fold("f1", "2026-01-01T00:00:00Z", "2026-01-10T00:00:00Z", [0.01]),
                fold("f2", "2026-01-09T00:00:00Z", "2026-01-20T00:00:00Z", [0.01]),
            ],
            "must not overlap or go backwards",
        ),
    ],
)
def test_rejects_invalid_fold_boundaries(folds, message):
    with pytest.raises(ValueError, match=message):
        summarize_walk_forward_robustness(folds)


def test_rejects_duplicate_fold_ids():
    same = fold("f1", "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z", [0.01])

    with pytest.raises(ValueError, match="duplicate fold_id"):
        summarize_walk_forward_robustness([same, same])


def test_rejects_invalid_net_return_series_via_shared_metric_contract():
    with pytest.raises(ValueError, match="returns must be finite"):
        summarize_walk_forward_robustness(
            [fold("f1", "2026-01-01T00:00:00Z", "2026-01-02T00:00:00Z", [float("nan")])]
        )


def test_optional_annualization_is_forwarded_to_each_fold():
    result = summarize_walk_forward_robustness(
        [
            fold("f1", "2026-01-01T00:00:00Z", "2026-02-01T00:00:00Z", [0.01, -0.01]),
            fold("f2", "2026-02-02T00:00:00Z", "2026-03-01T00:00:00Z", [0.02, -0.01]),
        ],
        periods_per_year=252,
    )

    assert all(
        item["metrics"]["annualization_periods_per_year"] == 252
        for item in result["folds"]
    )
