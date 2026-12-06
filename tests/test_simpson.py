"""Simpson's paradox detection."""

from __future__ import annotations

import pandas as pd

from retailpulse.simpson import detect_simpson


def test_detects_paradox_when_composition_dominates():
    before = _frame(
        {
            "A": (80.0, 800.0),
            "B": (100.0, 200.0),
            "C": (30.0, 100.0),
        }
    )
    after = _frame(
        {
            "A": (16.0, 200.0),
            "B": (320.0, 800.0),
            "C": (25.0, 100.0),
        }
    )
    result = detect_simpson(before, after, "segment", "numerator", "denominator")
    assert result["is_paradox"] is True
    assert result["aggregate_change"] > 0
    assert result["opposite_weight_share"] > 0.5
    assert result["warning"]


def test_no_paradox_when_directions_agree():
    before = _frame({"A": (10.0, 100.0), "B": (20.0, 100.0), "C": (30.0, 100.0)})
    after = _frame({"A": (20.0, 100.0), "B": (40.0, 100.0), "C": (60.0, 100.0)})
    result = detect_simpson(before, after, "segment", "numerator", "denominator")
    assert result["is_paradox"] is False


def test_no_movement_is_not_a_paradox():
    frame = _frame({"A": (10.0, 100.0), "B": (20.0, 100.0), "C": (30.0, 100.0)})
    result = detect_simpson(frame, frame, "segment", "numerator", "denominator")
    assert result["is_paradox"] is False
    assert result["aggregate_change"] == 0.0


def test_small_segments_are_excluded():
    before = _frame(
        {
            "A": (10.0, 100.0),
            "B": (20.0, 100.0),
            "C": (1.0, 100.0),
            "TINY": (100.0, 1.0),
        }
    )
    after = _frame(
        {
            "A": (8.0, 100.0),
            "B": (16.0, 100.0),
            "C": (0.5, 100.0),
            "TINY": (0.0, 1.0),
        }
    )
    result = detect_simpson(before, after, "segment", "numerator", "denominator")
    assert result["is_paradox"] is False


def _frame(values: dict[str, tuple[float, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "segment": list(values),
            "numerator": [pair[0] for pair in values.values()],
            "denominator": [pair[1] for pair in values.values()],
        }
    )
