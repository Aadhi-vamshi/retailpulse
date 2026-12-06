"""Specificity-weighted candidate ranking."""

from __future__ import annotations

import pandas as pd

from retailpulse.ranking import rank_candidates


def test_small_but_specific_segment_outranks_large_broad_segment():
    before = _frame({"BIG": 1000.0, "SMALL": 100.0})
    after = _frame({"BIG": 990.0, "SMALL": 50.0})
    ranked = rank_candidates(before, after, "value", ["segment"], additive=True)
    assert ranked[0]["segment"] == "SMALL"
    assert ranked[0]["diagnostic_score"] > ranked[1]["diagnostic_score"]


def test_tiny_segment_is_excluded_by_min_weight():
    before = _frame({"BIG": 1000.0, "TINY": 1.0})
    after = _frame({"BIG": 900.0, "TINY": 0.0})
    ranked = rank_candidates(before, after, "value", ["segment"], additive=True)
    tiny = next(item for item in ranked if item["segment"] == "TINY")
    assert tiny["diagnostic_score"] == 0.0
    assert ranked[0]["segment"] == "BIG"


def test_additive_ranking_exposes_contribution_and_weight():
    before = _frame({"A": 100.0, "B": 100.0})
    after = _frame({"A": 80.0, "B": 90.0})
    ranked = rank_candidates(before, after, "value", ["segment"], additive=True)
    expected_keys = {
        "dimension",
        "segment",
        "contribution",
        "weight_before",
        "relative_change",
    }
    for item in ranked:
        assert expected_keys <= set(item)
    assert sum(item["contribution"] for item in ranked) == -30.0


def test_ratio_ranking_uses_mix_and_rate_effects():
    before = _ratio_frame({"A": (10.0, 100.0), "B": (50.0, 100.0)})
    after = _ratio_frame({"A": (8.0, 100.0), "B": (40.0, 100.0)})
    ranked = rank_candidates(
        before,
        after,
        "average_order_value",
        ["segment"],
        additive=False,
        numerator="numerator",
        denominator="denominator",
    )
    assert ranked
    for item in ranked:
        assert {"mix_effect", "rate_effect", "contribution"} <= set(item)
        assert item["contribution"] == item["mix_effect"] + item["rate_effect"]


def test_ratio_ranking_detects_mix_only_change_when_segment_rates_are_stable():
    before = _ratio_frame({"A": (10.0, 100.0), "B": (90.0, 100.0)})
    # Segment rates remain 10% and 90%; only the denominator mix changes.
    after = _ratio_frame({"A": (5.0, 50.0), "B": (135.0, 150.0)})
    ranked = rank_candidates(
        before,
        after,
        "average_order_value",
        ["segment"],
        additive=False,
        numerator="numerator",
        denominator="denominator",
    )
    assert ranked
    assert all(item["relative_change"] == 0.0 for item in ranked)
    assert all(item["diagnostic_score"] > 0.0 for item in ranked)
    assert any(abs(item["mix_effect"]) > 0.0 for item in ranked)
    assert sum(item["contribution"] for item in ranked) == pytest.approx(0.20)


def test_ratio_ranking_requires_columns():
    import pytest

    with pytest.raises(ValueError):
        rank_candidates(
            _frame({"A": 1.0}),
            _frame({"A": 1.0}),
            "average_order_value",
            ["segment"],
            additive=False,
        )


def _frame(values: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame({"segment": list(values), "value": list(values.values())})


def _ratio_frame(values: dict[str, tuple[float, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "segment": list(values),
            "numerator": [pair[0] for pair in values.values()],
            "denominator": [pair[1] for pair in values.values()],
        }
    )
