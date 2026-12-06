"""Statistical significance utilities."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from retailpulse.significance import (
    benjamini_hochberg,
    bootstrap_ci_diff,
    bootstrap_ci_paired_diff,
    bootstrap_ci_paired_ratio,
    permutation_test_mean_diff,
    summarize_ratio_test,
    two_proportion_z_test,
)


def test_two_proportion_z_test_detects_large_difference():
    result = two_proportion_z_test(60, 100, 40, 100)
    assert result["difference"] == pytest.approx(0.20)
    assert result["p_value"] < 0.01
    assert result["significant"] is True
    assert result["ci_low"] < result["difference"] < result["ci_high"]


def test_two_proportion_z_test_handles_empty_sample():
    result = two_proportion_z_test(0, 0, 10, 100)
    assert result["significant"] is False
    assert np.isnan(result["p_value"])


def test_bootstrap_is_deterministic_for_a_fixed_seed():
    after = np.array([10.0, 12.0, 11.0, 13.0, 9.0])
    before = np.array([8.0, 9.0, 7.0, 10.0, 8.0])
    first = bootstrap_ci_diff(after, before, n_boot=500, seed=42)
    second = bootstrap_ci_diff(after, before, n_boot=500, seed=42)
    assert first == second
    assert first["ci_low"] <= first["difference"] <= first["ci_high"]


def test_bootstrap_ignores_non_finite_values():
    result = bootstrap_ci_diff(
        np.array([1.0, np.nan, 2.0]), np.array([1.0, 2.0]), n_boot=200
    )
    assert np.isfinite(result["difference"])


def test_paired_bootstrap_detects_consistent_matched_shift():
    before = np.arange(1, 31, dtype="float64")
    after = before + 2.0
    result = bootstrap_ci_paired_diff(after, before, n_boot=500, seed=7)
    assert result["difference"] == pytest.approx(2.0)
    assert result["ci_low"] == pytest.approx(2.0)
    assert result["ci_high"] == pytest.approx(2.0)
    assert result["significant"] is True
    assert result["n_pairs"] == 30


def test_paired_ratio_bootstrap_preserves_pooled_ratio_definition():
    before_num = np.array([1.0, 9.0, 10.0, 10.0])
    before_den = np.array([10.0, 10.0, 10.0, 10.0])
    after_num = np.array([2.0, 18.0, 10.0, 10.0])
    after_den = np.array([10.0, 20.0, 10.0, 10.0])
    result = bootstrap_ci_paired_ratio(
        after_num, after_den, before_num, before_den, n_boot=500, seed=9
    )
    expected = after_num.sum() / after_den.sum() - before_num.sum() / before_den.sum()
    assert result["difference"] == pytest.approx(expected)
    assert result["n_pairs"] == 4


def test_paired_bootstrap_rejects_unmatched_lengths():
    with pytest.raises(ValueError, match="equal length"):
        bootstrap_ci_paired_diff(np.array([1.0, 2.0]), np.array([1.0]))


def test_permutation_test_finds_clear_difference():
    rng = np.random.default_rng(3)
    after = rng.normal(10.0, 1.0, size=60)
    before = rng.normal(7.0, 1.0, size=60)
    result = permutation_test_mean_diff(after, before, n_permutations=500)
    assert result["difference"] > 0
    assert result["p_value"] < 0.05
    assert result["significant"] is True


def test_permutation_test_accepts_identical_samples():
    values = np.arange(20, dtype="float64")
    result = permutation_test_mean_diff(values, values, n_permutations=200)
    assert result["p_value"] > 0.05
    assert result["significant"] is False


def test_benjamini_hochberg_controls_discoveries():
    result = benjamini_hochberg([0.001, 0.02, 0.5], alpha=0.05)
    assert result["reject"].tolist() == [True, True, False]
    assert result["adjusted"].tolist()[0] == pytest.approx(0.003)


def test_benjamini_hochberg_handles_empty_input():
    result = benjamini_hochberg([])
    assert result["adjusted"].size == 0
    assert result["reject"].size == 0


def test_summarize_ratio_test_reads_cube_columns():
    before = pd.DataFrame({"cancelled_orders": [10.0], "orders": [100.0]})
    after = pd.DataFrame({"cancelled_orders": [30.0], "orders": [100.0]})
    result = summarize_ratio_test(after, before, "cancelled_orders", "orders")
    assert result["p_before"] == pytest.approx(0.10)
    assert result["p_after"] == pytest.approx(0.30)
    assert result["significant"] is True
