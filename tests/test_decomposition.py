"""Decomposition invariants: additive and mix/rate reconciliation."""

from __future__ import annotations

import pytest

from retailpulse.decomposition import additive_decomposition, mix_rate_decomposition


def test_additive_decomposition_reconciles_exactly(cube_frame):
    before = cube_frame[cube_frame["date"] < "2018-01-15"]
    after = cube_frame[cube_frame["date"] >= "2018-01-15"]
    for dimension in ("customer_state", "product_category", "payment_type"):
        result = additive_decomposition(before, after, dimension, "revenue")
        total_change = float(after["revenue"].sum() - before["revenue"].sum())
        assert result["delta"].sum() == pytest.approx(total_change, abs=1e-6)
        assert result.attrs["total_change"] == pytest.approx(total_change)


def test_additive_decomposition_includes_missing_segments():
    before = _frame({"A": 10.0, "B": 20.0})
    after = _frame({"A": 15.0, "C": 5.0})
    result = additive_decomposition(before, after, "segment", "value")
    by_segment = result.set_index("segment")
    assert set(by_segment.index) == {"A", "B", "C"}
    assert by_segment.loc["B", "after"] == 0.0
    assert by_segment.loc["C", "before"] == 0.0
    assert result["delta"].sum() == pytest.approx(-10.0)


def test_mix_rate_decomposition_reconciles(ratio_frames):
    before, after = ratio_frames
    decomposition = mix_rate_decomposition(
        before, after, "segment", "numerator", "denominator"
    )
    assert decomposition["reconciled"] is True
    assert decomposition["mix_effect"] + decomposition["rate_effect"] == pytest.approx(
        decomposition["total_change"], abs=1e-9
    )
    assert decomposition["rate_after"] - decomposition["rate_before"] == pytest.approx(
        decomposition["total_change"]
    )


def test_segment_mix_effects_sum_to_aggregate(ratio_frames):
    before, after = ratio_frames
    decomposition = mix_rate_decomposition(
        before, after, "segment", "numerator", "denominator"
    )
    segments = decomposition["segments"]
    assert segments["mix_effect"].sum() == pytest.approx(
        decomposition["mix_effect"], abs=1e-9
    )
    assert segments["rate_effect"].sum() == pytest.approx(
        decomposition["rate_effect"], abs=1e-9
    )


def test_mix_effect_is_zero_when_weights_are_stable():
    before = _ratio_frame({"A": (10, 100), "B": (50, 100)})
    after = _ratio_frame({"A": (20, 100), "B": (100, 100)})
    decomposition = mix_rate_decomposition(
        before, after, "segment", "numerator", "denominator"
    )
    assert decomposition["mix_effect"] == pytest.approx(0.0, abs=1e-12)
    assert decomposition["rate_effect"] == pytest.approx(
        decomposition["total_change"], abs=1e-12
    )


def test_zero_denominator_is_handled_safely():
    before = _ratio_frame({"A": (0, 0)})
    after = _ratio_frame({"A": (0, 0)})
    decomposition = mix_rate_decomposition(
        before, after, "segment", "numerator", "denominator"
    )
    assert decomposition["total_change"] == 0.0
    assert decomposition["reconciled"] is True


def test_missing_columns_raise():
    with pytest.raises(ValueError):
        additive_decomposition(
            _frame({"A": 1.0}), _frame({"A": 2.0}), "segment", "revenue"
        )


def _frame(values: dict[str, float]):
    import pandas as pd

    return pd.DataFrame(
        {"segment": list(values), "value": list(values.values())}
    )


def _ratio_frame(values: dict[str, tuple[float, float]]):
    import pandas as pd

    return pd.DataFrame(
        {
            "segment": list(values),
            "numerator": [pair[0] for pair in values.values()],
            "denominator": [pair[1] for pair in values.values()],
        }
    )
