"""Statistical significance utilities.

* Two-proportion z-test for rates (cancellation rate, conversion-style KPIs).
* Bootstrap confidence intervals for averages and ratios.
* Permutation test for mean differences where distributional assumptions are
  uncomfortable.
* Benjamini-Hochberg correction for the multiple segments examined during a
  root-cause investigation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def two_proportion_z_test(
    successes_after: int,
    n_after: int,
    successes_before: int,
    n_before: int,
    *,
    alpha: float = 0.05,
) -> dict[str, float | bool]:
    """Two-sided two-proportion z-test with an unpooled confidence interval."""
    if n_after <= 0 or n_before <= 0:
        return {
            "p_after": float("nan"),
            "p_before": float("nan"),
            "difference": float("nan"),
            "z_stat": float("nan"),
            "p_value": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "significant": False,
        }
    p_after = successes_after / n_after
    p_before = successes_before / n_before
    pooled = (successes_after + successes_before) / (n_after + n_before)
    standard_error = np.sqrt(pooled * (1 - pooled) * (1 / n_after + 1 / n_before))
    if standard_error == 0:
        z_stat = 0.0
        p_value = 1.0
    else:
        z_stat = (p_after - p_before) / standard_error
        p_value = float(2 * stats.norm.sf(abs(z_stat)))
    unpooled_se = np.sqrt(
        p_after * (1 - p_after) / n_after + p_before * (1 - p_before) / n_before
    )
    z_critical = stats.norm.ppf(1 - alpha / 2)
    difference = p_after - p_before
    return {
        "p_after": float(p_after),
        "p_before": float(p_before),
        "difference": float(difference),
        "z_stat": float(z_stat),
        "p_value": float(p_value),
        "ci_low": float(difference - z_critical * unpooled_se),
        "ci_high": float(difference + z_critical * unpooled_se),
        "significant": bool(p_value < alpha),
    }


def bootstrap_ci_diff(
    after_values: np.ndarray | pd.Series,
    before_values: np.ndarray | pd.Series,
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, float]:
    """Percentile bootstrap CI for the difference in means (after - before)."""
    after = np.asarray(after_values, dtype="float64")
    before = np.asarray(before_values, dtype="float64")
    after = after[np.isfinite(after)]
    before = before[np.isfinite(before)]
    if after.size == 0 or before.size == 0:
        return {
            "difference": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "significant": False,
        }
    rng = np.random.default_rng(seed)
    differences = np.empty(n_boot)
    for index in range(n_boot):
        sample_after = rng.choice(after, size=after.size, replace=True)
        sample_before = rng.choice(before, size=before.size, replace=True)
        differences[index] = sample_after.mean() - sample_before.mean()
    low, high = np.percentile(differences, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "difference": float(after.mean() - before.mean()),
        "ci_low": float(low),
        "ci_high": float(high),
        "significant": bool(low > 0 or high < 0),
    }


def bootstrap_ci_paired_diff(
    after_values: np.ndarray | pd.Series,
    before_values: np.ndarray | pd.Series,
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, float | bool | int]:
    """Paired percentile bootstrap CI for matched observations (after - before).

    Pairing preserves shared weekday/seasonal effects when each after observation
    is matched to its own expected baseline observation.
    """
    after = np.asarray(after_values, dtype="float64")
    before = np.asarray(before_values, dtype="float64")
    if after.shape != before.shape:
        raise ValueError("Paired bootstrap requires arrays of equal length.")
    valid = np.isfinite(after) & np.isfinite(before)
    differences = after[valid] - before[valid]
    if differences.size == 0:
        return {
            "difference": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "significant": False,
            "n_pairs": 0,
        }
    rng = np.random.default_rng(seed)
    samples = np.empty(n_boot, dtype="float64")
    for index in range(n_boot):
        samples[index] = rng.choice(differences, size=differences.size, replace=True).mean()
    low, high = np.percentile(samples, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "difference": float(differences.mean()),
        "ci_low": float(low),
        "ci_high": float(high),
        "significant": bool(low > 0 or high < 0),
        "n_pairs": int(differences.size),
    }


def bootstrap_ci_paired_ratio(
    after_numerator: np.ndarray | pd.Series,
    after_denominator: np.ndarray | pd.Series,
    before_numerator: np.ndarray | pd.Series,
    before_denominator: np.ndarray | pd.Series,
    *,
    n_boot: int = 2000,
    alpha: float = 0.05,
    seed: int = 42,
) -> dict[str, float | bool | int]:
    """Paired day-level bootstrap for a ratio of pooled additive components.

    Each resampled day contributes its numerator and denominator together. This
    preserves the aggregate ratio definition and the matched-day dependence.
    """
    arrays = [
        np.asarray(values, dtype="float64")
        for values in (
            after_numerator,
            after_denominator,
            before_numerator,
            before_denominator,
        )
    ]
    if len({array.size for array in arrays}) != 1:
        raise ValueError("Paired ratio bootstrap requires arrays of equal length.")
    valid = np.logical_and.reduce([np.isfinite(array) for array in arrays])
    valid &= (arrays[1] > 0) & (arrays[3] > 0)
    after_num, after_den, before_num, before_den = [
        array[valid] for array in arrays
    ]
    if after_num.size == 0:
        return {
            "difference": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
            "significant": False,
            "n_pairs": 0,
        }
    difference = (
        float(after_num.sum() / after_den.sum())
        - float(before_num.sum() / before_den.sum())
    )
    rng = np.random.default_rng(seed)
    estimates = np.empty(n_boot, dtype="float64")
    for index in range(n_boot):
        sample = rng.integers(0, after_num.size, size=after_num.size)
        after_rate = after_num[sample].sum() / after_den[sample].sum()
        before_rate = before_num[sample].sum() / before_den[sample].sum()
        estimates[index] = after_rate - before_rate
    low, high = np.percentile(estimates, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return {
        "difference": difference,
        "ci_low": float(low),
        "ci_high": float(high),
        "significant": bool(low > 0 or high < 0),
        "n_pairs": int(after_num.size),
    }


def permutation_test_mean_diff(
    after_values: np.ndarray | pd.Series,
    before_values: np.ndarray | pd.Series,
    *,
    n_permutations: int = 2000,
    seed: int = 42,
) -> dict[str, float]:
    """Two-sided permutation test for a difference in means."""
    after = np.asarray(after_values, dtype="float64")
    before = np.asarray(before_values, dtype="float64")
    after = after[np.isfinite(after)]
    before = before[np.isfinite(before)]
    if after.size == 0 or before.size == 0:
        return {"difference": float("nan"), "p_value": float("nan"), "significant": False}
    observed = after.mean() - before.mean()
    pooled = np.concatenate([after, before])
    rng = np.random.default_rng(seed)
    extreme = 0
    for _ in range(n_permutations):
        shuffled = rng.permutation(pooled)
        permuted = shuffled[: after.size].mean() - shuffled[after.size :].mean()
        if abs(permuted) >= abs(observed):
            extreme += 1
    p_value = (extreme + 1) / (n_permutations + 1)
    return {
        "difference": float(observed),
        "p_value": float(p_value),
        "significant": bool(p_value < 0.05),
    }


def benjamini_hochberg(
    p_values: list[float] | np.ndarray, alpha: float = 0.05
) -> dict[str, object]:
    """Benjamini-Hochberg FDR control; returns adjusted p-values and decisions."""
    values = np.asarray(p_values, dtype="float64")
    count = values.size
    if count == 0:
        return {"adjusted": np.array([]), "reject": np.array([], dtype=bool), "alpha": alpha}
    order = np.argsort(values)
    ranked = values[order]
    adjusted_sorted = ranked * count / np.arange(1, count + 1)
    adjusted_sorted = np.minimum.accumulate(adjusted_sorted[::-1])[::-1]
    adjusted_sorted = np.clip(adjusted_sorted, 0, 1)
    adjusted = np.empty_like(adjusted_sorted)
    adjusted[order] = adjusted_sorted
    return {
        "adjusted": adjusted,
        "reject": adjusted <= alpha,
        "alpha": alpha,
    }


def summarize_ratio_test(
    after: pd.DataFrame,
    before: pd.DataFrame,
    numerator: str,
    denominator: str,
) -> dict[str, object]:
    """Convenience wrapper for cube-style numerator/denominator frames."""
    successes_after = float(after[numerator].sum())
    n_after = float(after[denominator].sum())
    successes_before = float(before[numerator].sum())
    n_before = float(before[denominator].sum())
    result = two_proportion_z_test(successes_after, n_after, successes_before, n_before)
    result.update(
        {
            "numerator": numerator,
            "denominator": denominator,
            "successes_after": successes_after,
            "n_after": n_after,
            "successes_before": successes_before,
            "n_before": n_before,
            "sample_size_warning": bool(min(n_after, n_before) < 30),
        }
    )
    return result
