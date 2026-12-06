"""Baseline modelling for daily KPI series.

Two complementary baselines are produced:

1. A previous-four-week same-weekday average, which is robust to the strong
   weekday seasonality of e-commerce and easy to explain to business users.
2. An STL decomposition (trend + weekly seasonality + residual), used to
   separate structural growth from genuine shocks.

Anomalies are flagged from the robust z-score of the residual
``actual - same_weekday_expected``. The robust sigma is ``1.4826 * MAD``, which
is not distorted by the very outliers we are trying to find.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

MAD_SCALE = 1.4826
DEFAULT_WEEKS = 4
DEFAULT_MIN_OBSERVATIONS = 3


def to_daily_series(
    frame: pd.DataFrame,
    date_col: str = "date",
    value_col: str = "revenue",
    *,
    fill_value: float | None = 0.0,
) -> pd.Series:
    """Aggregate a frame to a complete daily series on a continuous date index.

    ``fill_value=0`` is correct for additive KPIs (a day with no orders really
    did generate zero revenue). Pass ``None`` for ratio KPIs so missing days stay
    missing instead of being imputed as zero.
    """
    if frame.empty:
        return pd.Series(dtype="float64", name=value_col)
    working = frame[[date_col, value_col]].copy()
    working[date_col] = pd.to_datetime(working[date_col])
    series = working.groupby(date_col, observed=True)[value_col].sum().sort_index()
    full_index = pd.date_range(series.index.min(), series.index.max(), freq="D")
    series = series.reindex(full_index)
    if fill_value is not None:
        series = series.fillna(fill_value)
    series.index.name = date_col
    series.name = value_col
    return series.astype("float64")


def same_weekday_baseline(
    series: pd.Series,
    weeks: int = DEFAULT_WEEKS,
    min_observations: int = DEFAULT_MIN_OBSERVATIONS,
) -> pd.Series:
    """Mean of the same weekday over the previous ``weeks`` weeks.

    Requires at least ``min_observations`` non-null historical points; otherwise
    the expected value is NaN and the date is excluded from anomaly scoring.
    """
    expected = pd.Series(np.nan, index=series.index, dtype="float64")
    values = series.to_numpy(dtype="float64")
    for position in range(len(series)):
        history: list[float] = []
        for lag in range(1, weeks + 1):
            source = position - 7 * lag
            if source >= 0 and not np.isnan(values[source]):
                history.append(values[source])
        if len(history) >= min_observations:
            expected.iloc[position] = float(np.mean(history))
    return expected


def stl_decomposition(series: pd.Series, period: int = 7) -> pd.DataFrame:
    """STL decomposition on an interpolated daily series.

    Returns columns ``observed``, ``trend``, ``seasonal`` and ``resid``. If the
    series is too short for two full seasonal periods, the trend/seasonal columns
    are NaN and only the observed series is returned.
    """
    from statsmodels.tsa.seasonal import STL

    working = series.copy()
    if working.isna().any():
        working = working.interpolate(method="time").ffill().bfill()
    result = pd.DataFrame(index=series.index)
    result["observed"] = series
    if len(working) < 2 * period or working.nunique(dropna=True) < 2:
        result["trend"] = np.nan
        result["seasonal"] = np.nan
        result["resid"] = np.nan
        return result
    decomposition = STL(working, period=period, robust=True).fit()
    result["trend"] = decomposition.trend
    result["seasonal"] = decomposition.seasonal
    result["resid"] = decomposition.resid
    return result


def robust_sigma(values: pd.Series) -> float:
    """MAD-based standard deviation estimate, with safe fallbacks."""
    clean = values.dropna().to_numpy(dtype="float64")
    if clean.size == 0:
        return float("nan")
    median = float(np.median(clean))
    mad = float(np.median(np.abs(clean - median)))
    sigma = MAD_SCALE * mad
    if sigma > 0:
        return sigma
    # Degenerate MAD (more than half the residuals identical). Fall back to the
    # mean absolute deviation, then to zero so callers can treat z as neutral.
    mean_abs = float(np.mean(np.abs(clean - median)))
    return mean_abs if mean_abs > 0 else 0.0


def robust_z_scores(residuals: pd.Series) -> pd.Series:
    """Robust z-score of residuals using a single MAD estimate over the window."""
    sigma = robust_sigma(residuals)
    if not np.isfinite(sigma) or sigma == 0:
        return pd.Series(0.0, index=residuals.index, dtype="float64")
    median = float(residuals.dropna().median())
    return (residuals - median) / sigma


def build_baseline(series: pd.Series, weeks: int = DEFAULT_WEEKS) -> pd.DataFrame:
    """Assemble actual, expected, residual, bands and STL diagnostics."""
    expected = same_weekday_baseline(series, weeks=weeks)
    residual = series - expected
    sigma = robust_sigma(residual)
    stl = stl_decomposition(series)
    frame = pd.DataFrame(
        {
            "date": series.index,
            "actual": series.to_numpy(dtype="float64"),
            "expected": expected.to_numpy(dtype="float64"),
            "residual": residual.to_numpy(dtype="float64"),
            "robust_z": robust_z_scores(residual).to_numpy(dtype="float64"),
            "sigma": sigma,
            "expected_lower": expected.to_numpy(dtype="float64") - 2 * sigma,
            "expected_upper": expected.to_numpy(dtype="float64") + 2 * sigma,
        }
    )
    frame["stl_trend"] = stl["trend"].to_numpy(dtype="float64")
    frame["stl_seasonal"] = stl["seasonal"].to_numpy(dtype="float64")
    frame["stl_resid"] = stl["resid"].to_numpy(dtype="float64")
    return frame
