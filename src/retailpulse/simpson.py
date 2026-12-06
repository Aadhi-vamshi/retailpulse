"""Simpson's paradox detection for ratio KPIs.

A paradox is reported only when the aggregate ratio moves in one direction while
the weighted majority of sufficiently large segments moves in the other. Small
segments are excluded to avoid declaring a paradox from noise, and at least three
relevant segments are required.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from retailpulse.decomposition import mix_rate_decomposition


def detect_simpson(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimension: str,
    numerator: str,
    denominator: str,
    *,
    min_segments: int = 3,
    min_weight: float = 0.02,
) -> dict[str, object]:
    decomposition = mix_rate_decomposition(before, after, dimension, numerator, denominator)
    segments = decomposition["segments"].copy()
    aggregate_before = float(decomposition["rate_before"])
    aggregate_after = float(decomposition["rate_after"])
    aggregate_change = aggregate_after - aggregate_before

    if aggregate_change == 0 or segments.empty:
        return {
            "is_paradox": False,
            "aggregate_before": aggregate_before,
            "aggregate_after": aggregate_after,
            "aggregate_change": aggregate_change,
            "relevant_segments": 0,
            "opposite_weight_share": 0.0,
            "segments": segments,
            "warning": "No aggregate movement to explain.",
        }

    aggregate_direction = 1 if aggregate_change > 0 else -1
    relevant = segments[
        (segments["weight_before"] >= min_weight) & segments["rate_before"].notna()
    ].copy()
    relevant["segment_change"] = relevant["rate_after"] - relevant["rate_before"]
    relevant = relevant[relevant["segment_change"] != 0]
    relevant_weight = float(relevant["weight_before"].sum())

    if len(relevant) < min_segments or relevant_weight <= 0:
        return {
            "is_paradox": False,
            "aggregate_before": aggregate_before,
            "aggregate_after": aggregate_after,
            "aggregate_change": aggregate_change,
            "relevant_segments": int(len(relevant)),
            "opposite_weight_share": 0.0,
            "segments": relevant,
            "warning": "Not enough comparable segments to test for Simpson's paradox.",
        }

    opposite = relevant[np.sign(relevant["segment_change"]) != aggregate_direction]
    opposite_weight = float(opposite["weight_before"].sum())
    opposite_share = opposite_weight / relevant_weight
    is_paradox = opposite_share > 0.5

    warning = (
        f"Aggregate {numerator} per {denominator} moved {aggregate_change:+.4f}, but "
        f"{opposite_share:.0%} of baseline volume sits in segments moving the other way. "
        "Read segment-level results before acting on the aggregate."
        if is_paradox
        else "Aggregate and weighted segment directions agree."
    )

    return {
        "is_paradox": bool(is_paradox),
        "aggregate_before": aggregate_before,
        "aggregate_after": aggregate_after,
        "aggregate_change": aggregate_change,
        "relevant_segments": int(len(relevant)),
        "opposite_segments": int(len(opposite)),
        "opposite_weight_share": float(opposite_share),
        "segments": relevant.sort_values(
            "weight_before", ascending=False
        ).reset_index(drop=True),
        "warning": warning,
    }
