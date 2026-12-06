"""Baseline and anomaly-detection invariants."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retailpulse.anomaly import detect_anomalies, severity_from_z, summarize_anomalies
from retailpulse.baseline import (
    build_baseline,
    robust_sigma,
    robust_z_scores,
    same_weekday_baseline,
    to_daily_series,
)


def test_to_daily_series_fills_missing_days_with_zero():
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2018-01-01", "2018-01-03"]),
            "value": [10.0, 30.0],
        }
    )
    series = to_daily_series(frame, value_col="value", fill_value=0.0)
    assert list(series.index) == list(pd.date_range("2018-01-01", "2018-01-03"))
    assert series.tolist() == [10.0, 0.0, 30.0]


def test_to_daily_series_keeps_missing_for_ratio_kpis():
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2018-01-01", "2018-01-03"]),
            "value": [0.5, 0.7],
        }
    )
    series = to_daily_series(frame, value_col="value", fill_value=None)
    assert series.isna().sum() == 1


def test_same_weekday_baseline_uses_previous_weeks():
    values = pd.Series(np.arange(1, 36, dtype="float64"))
    expected = same_weekday_baseline(values, weeks=4, min_observations=3)
    # Day 29 (position 28) has four prior same-weekday observations.
    assert expected.iloc[28] == pytest.approx(np.mean([1, 8, 15, 22]))
    # Day 15 (position 14) has only two prior observations, so it stays NaN.
    assert np.isnan(expected.iloc[14])


def test_robust_sigma_matches_mad_scale():
    values = pd.Series([1.0, 2.0, 3.0, 4.0, 5.0])
    assert robust_sigma(values) == pytest.approx(1.4826, rel=1e-6)


def test_robust_sigma_falls_back_when_mad_is_zero():
    values = pd.Series([0.0] * 9 + [200.0])
    assert robust_sigma(values) == pytest.approx(20.0)


def test_robust_z_scores_are_centred_and_scaled():
    residuals = pd.Series([0.0] * 9 + [200.0])
    z = robust_z_scores(residuals)
    assert z.iloc[:-1].abs().max() == pytest.approx(0.0)
    assert z.iloc[-1] == pytest.approx(10.0)


def test_build_baseline_exposes_expected_columns():
    index = pd.date_range("2018-01-01", periods=35, freq="D")
    series = pd.Series(np.linspace(100, 200, len(index)), index=index)
    frame = build_baseline(series)
    for column in (
        "date",
        "actual",
        "expected",
        "residual",
        "robust_z",
        "sigma",
        "expected_lower",
        "expected_upper",
        "stl_trend",
        "stl_seasonal",
        "stl_resid",
    ):
        assert column in frame.columns
    assert frame["expected"].notna().sum() == len(index) - 21


def test_detect_anomalies_flags_only_extreme_residuals():
    index = pd.date_range("2018-01-01", periods=10, freq="D")
    baseline = pd.DataFrame(
        {
            "date": index,
            "actual": [100.0] * 9 + [300.0],
            "expected": [100.0] * 10,
            "residual": [0.0] * 9 + [200.0],
            "robust_z": [0.0] * 9 + [10.0],
        }
    )
    flagged = detect_anomalies(baseline, "revenue")
    assert len(flagged) == 1
    row = flagged.iloc[0]
    assert row["severity"] == "critical"
    assert row["direction"] == "above"
    assert "revenue" in row["explanation"]


def test_detect_anomalies_requires_expected_value():
    baseline = pd.DataFrame(
        {
            "date": pd.date_range("2018-01-01", periods=2, freq="D"),
            "actual": [100.0, 300.0],
            "expected": [100.0, np.nan],
            "residual": [0.0, np.nan],
            "robust_z": [0.0, 10.0],
        }
    )
    flagged = detect_anomalies(baseline, "revenue")
    assert flagged.empty


def test_severity_thresholds():
    assert severity_from_z(5.2) == "critical"
    assert severity_from_z(4.1) == "high"
    assert severity_from_z(3.2) == "medium"
    assert severity_from_z(1.0) == "normal"
    assert severity_from_z(0.0, pct_deviation=0.80) == "critical"


def test_summarize_anomalies_handles_empty_and_non_empty():
    empty = summarize_anomalies(pd.DataFrame(columns=["severity", "date"]))
    assert empty["count"] == 0
    flagged = pd.DataFrame(
        {
            "severity": ["high", "critical"],
            "date": pd.to_datetime(["2018-01-01", "2018-01-02"]),
            "direction": ["above", "below"],
            "explanation": ["a", "b"],
        }
    )
    summary = summarize_anomalies(flagged)
    assert summary["count"] == 2
    assert summary["latest"]["date"] == "2018-01-02"
