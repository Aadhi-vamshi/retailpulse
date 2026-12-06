"""Metric autopsy engine shared with the Streamlit app."""

from __future__ import annotations

import pandas as pd
import pytest

from retailpulse.autopsy import period_slice, run_autopsy


def test_additive_autopsy_reconciles_waterfall(cube_frame):
    result = run_autopsy(
        cube_frame,
        "revenue",
        ("2018-01-15", "2018-01-28"),
        ("2018-01-01", "2018-01-14"),
        ["customer_state", "product_category"],
    )
    assert result["kpi"] == "revenue"
    assert result["waterfall"][0]["label"] == "Before"
    assert result["waterfall"][-1]["label"] == "After"
    assert result["waterfall"][-1]["value"] == pytest.approx(result["total_after"])
    delta_sum = sum(
        step["value"] for step in result["waterfall"] if step["kind"] == "delta"
    )
    assert result["total_before"] + delta_sum == pytest.approx(
        result["total_after"], abs=1e-6
    )
    assert result["narrative"]


def test_ratio_autopsy_reports_mix_and_rate(cube_frame):
    result = run_autopsy(
        cube_frame,
        "average_order_value",
        ("2018-01-15", "2018-01-28"),
        ("2018-01-01", "2018-01-14"),
        ["customer_state", "product_category"],
    )
    assert result["waterfall"] is None
    assert result["mix_rate"]
    for row in result["mix_rate"]:
        assert {"dimension", "mix_effect", "rate_effect", "total_change"} <= set(row)
    assert result["narrative"]


def test_period_slice_bounds_are_inclusive(cube_frame):
    sliced = period_slice(cube_frame, "2018-01-02", "2018-01-03")
    assert sliced["date"].min() == pd.Timestamp("2018-01-02")
    assert sliced["date"].max() == pd.Timestamp("2018-01-03")


def test_empty_window_raises(cube_frame):
    with pytest.raises(ValueError):
        run_autopsy(
            cube_frame,
            "revenue",
            ("2019-01-01", "2019-01-02"),
            ("2018-01-01", "2018-01-14"),
            ["customer_state"],
        )
