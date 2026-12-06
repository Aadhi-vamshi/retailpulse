"""Variance decomposition for additive and ratio KPIs.

Additive KPIs
    delta_segment = value_after - value_before
    sum(delta_segment) = total change            (exact reconciliation)

Ratio KPIs (mix vs rate)
    w_s = denominator_s / total_denominator
    r_s = numerator_s / denominator_s
    mix  = sum((w1 - w0) * r0)                   (aggregate, exact)
    mix_s = (w1 - w0) * (r0 - R0)                (per-segment, centred)
    rate = sum(w1 * (r1 - r0))
    mix + rate = R1 - R0                         (exact reconciliation)

The per-segment mix effect is centred on the aggregate baseline rate ``R0`` so a
single segment can be read in isolation. Because the weights sum to one in both
periods, the centred segment effects still sum to the aggregate mix effect.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

RECONCILIATION_TOLERANCE = 1e-9


def _segment_frame(
    frame: pd.DataFrame, dimension: str, numerator: str, denominator: str | None = None
) -> pd.DataFrame:
    columns = [dimension, numerator] + ([denominator] if denominator else [])
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"Frame missing columns: {missing}")
    aggregation = {numerator: "sum"}
    if denominator:
        aggregation[denominator] = "sum"
    return frame.groupby(dimension, observed=True).agg(aggregation).astype("float64")


def additive_decomposition(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimension: str,
    value_column: str,
) -> pd.DataFrame:
    """Segment-level additive change with exact reconciliation to the total."""
    b = _segment_frame(before, dimension, value_column)
    a = _segment_frame(after, dimension, value_column)
    segments = b.index.union(a.index)
    result = pd.DataFrame(index=segments)
    result["before"] = b[value_column].reindex(segments).fillna(0.0)
    result["after"] = a[value_column].reindex(segments).fillna(0.0)
    result["delta"] = result["after"] - result["before"]
    total_change = float(result["delta"].sum())
    result["share_of_change"] = (
        result["delta"] / total_change if total_change != 0 else np.nan
    )
    absolute_total = float(result["delta"].abs().sum())
    result["abs_share"] = (
        result["delta"].abs() / absolute_total if absolute_total != 0 else 0.0
    )
    result = result.reset_index().rename(columns={dimension: "segment"})
    result.attrs["total_change"] = total_change
    return (
        result.sort_values("delta", key=lambda column: column.abs(), ascending=False)
        .reset_index(drop=True)
    )


def mix_rate_decomposition(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimension: str,
    numerator: str,
    denominator: str,
) -> dict[str, object]:
    """Decompose a ratio change into mix and rate effects per segment."""
    b = _segment_frame(before, dimension, numerator, denominator)
    a = _segment_frame(after, dimension, numerator, denominator)
    segments = b.index.union(a.index)
    b = b.reindex(segments).fillna(0.0)
    a = a.reindex(segments).fillna(0.0)

    total_denominator_before = float(b[denominator].sum())
    total_denominator_after = float(a[denominator].sum())
    if total_denominator_before <= 0 or total_denominator_after <= 0:
        empty = pd.DataFrame(
            {
                "segment": segments,
                "weight_before": 0.0,
                "weight_after": 0.0,
                "rate_before": 0.0,
                "rate_after": 0.0,
                "mix_effect": 0.0,
                "rate_effect": 0.0,
                "total_effect": 0.0,
            }
        )
        return {
            "segments": empty,
            "mix_effect": 0.0,
            "rate_effect": 0.0,
            "total_change": 0.0,
            "rate_before": 0.0,
            "rate_after": 0.0,
            "reconciled": True,
        }

    weight_before = b[denominator] / total_denominator_before
    weight_after = a[denominator] / total_denominator_after
    rate_before = _safe_ratio(b[numerator], b[denominator])
    rate_after = _safe_ratio(a[numerator], a[denominator])

    aggregate_rate_before = float(b[numerator].sum() / total_denominator_before)
    # Segment mix effects are centred on the aggregate baseline rate so each
    # segment is interpretable in isolation. They still sum to the aggregate
    # mix effect because the weights sum to one in both periods.
    mix = (weight_after - weight_before) * (rate_before - aggregate_rate_before)
    rate = weight_after * (rate_after - rate_before)

    result = pd.DataFrame(
        {
            "segment": segments,
            "weight_before": weight_before.to_numpy(dtype="float64"),
            "weight_after": weight_after.to_numpy(dtype="float64"),
            "rate_before": rate_before.to_numpy(dtype="float64"),
            "rate_after": rate_after.to_numpy(dtype="float64"),
            "mix_effect": mix.to_numpy(dtype="float64"),
            "rate_effect": rate.to_numpy(dtype="float64"),
        }
    )
    result["total_effect"] = result["mix_effect"] + result["rate_effect"]

    aggregate_before = float(b[numerator].sum() / total_denominator_before)
    aggregate_after = float(a[numerator].sum() / total_denominator_after)
    total_change = aggregate_after - aggregate_before
    mix_total = float(result["mix_effect"].sum())
    rate_total = float(result["rate_effect"].sum())
    reconciled = abs((mix_total + rate_total) - total_change) <= max(
        RECONCILIATION_TOLERANCE, abs(total_change) * 1e-9
    )
    result = result.sort_values(
        "total_effect", key=lambda column: column.abs(), ascending=False
    ).reset_index(drop=True)
    return {
        "segments": result,
        "mix_effect": mix_total,
        "rate_effect": rate_total,
        "total_change": total_change,
        "rate_before": aggregate_before,
        "rate_after": aggregate_after,
        "reconciled": bool(reconciled),
    }


def _safe_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    """Element-wise ratio that returns 0 where the denominator is non-positive."""
    denominator_values = denominator.to_numpy(dtype="float64")
    numerator_values = numerator.to_numpy(dtype="float64")
    ratio = np.zeros_like(numerator_values)
    mask = denominator_values > 0
    ratio[mask] = numerator_values[mask] / denominator_values[mask]
    return pd.Series(ratio, index=numerator.index)
