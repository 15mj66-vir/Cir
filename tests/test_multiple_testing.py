import pytest

from akhand_arth.multiple_testing import benjamini_hochberg


def test_bh_adjustment_matches_known_example_and_preserves_input_order():
    raw = (0.01, 0.04, 0.03, 0.002)
    adjusted = benjamini_hochberg(raw)
    assert adjusted == pytest.approx((0.02, 0.04, 0.04, 0.008))


def test_bh_is_monotone_in_sorted_p_value_order():
    raw = (0.04, 0.001, 0.02, 0.03)
    adjusted = benjamini_hochberg(raw)
    pairs = sorted(zip(raw, adjusted, strict=True))
    assert [value for _, value in pairs] == sorted(value for _, value in pairs)


def test_bh_handles_empty_singleton_ties_and_full_one():
    assert benjamini_hochberg(()) == ()
    assert benjamini_hochberg((0.03,)) == (0.03,)
    assert benjamini_hochberg((0.02, 0.02, 0.02)) == pytest.approx((0.02, 0.02, 0.02))
    assert benjamini_hochberg((1.0, 1.0)) == (1.0, 1.0)


@pytest.mark.parametrize(
    "values",
    [(float("nan"),), (float("inf"),), (-0.1,), (1.1,), (True,), ("0.1",)],
)
def test_bh_rejects_invalid_p_values(values):
    with pytest.raises(ValueError):
        benjamini_hochberg(values)


def test_bh_supports_large_candidate_sets_without_fixed_ceiling():
    raw = tuple((index + 1) / 20000 for index in range(20000))
    adjusted = benjamini_hochberg(raw)
    assert len(adjusted) == 20000
    assert all(0 <= value <= 1 for value in adjusted)
