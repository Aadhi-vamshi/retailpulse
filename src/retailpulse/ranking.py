"""Segment ranking for root-cause diagnosis.

Raw contribution alone favours large segments: a segment holding half the
business will almost always show the biggest absolute movement. RetailPulse ranks
segments by a *specificity-weighted* relative change::

    score = |relative change in the segment| x sqrt(baseline weight)

Segments below a minimum baseline weight are excluded from the ranking so a
handful of noisy transactions cannot masquerade as a root cause. The raw
contribution is still returned for the waterfall and the contribution table.
"""

from __future__ import annotations

import math

import pandas as pd

from retailpulse.decomposition import additive_decomposition, mix_rate_decomposition

MIN_WEIGHT = 0.01


def rank_candidates(
    before: pd.DataFrame,
    after: pd.DataFrame,
    kpi: str,
    dimensions: list[str],
    *,
    additive: bool,
    numerator: str | None = None,
    denominator: str | None = None,
    min_weight: float = MIN_WEIGHT,
) -> list[dict[str, object]]:
    candidates: list[dict[str, object]] = []
    if additive:
        total_before = float(before[kpi].sum())
        for dimension in dimensions:
            contributions = additive_decomposition(before, after, dimension, kpi)
            for row in contributions.itertuples(index=False):
                before_value = float(row.before)
                weight = before_value / total_before if total_before else 0.0
                relative = float(row.delta) / before_value if before_value else 0.0
                score = (
                    abs(relative) * math.sqrt(weight) if weight >= min_weight else 0.0
                )
                candidates.append(
                    {
                        "dimension": dimension,
                        "segment": row.segment,
                        "contribution": float(row.delta),
                        "before": before_value,
                        "after": float(row.after),
                        "weight_before": weight,
                        "relative_change": relative,
                        "diagnostic_score": score,
                    }
                )
    else:
        if numerator is None or denominator is None:
            raise ValueError("Ratio ranking requires numerator and denominator columns.")
        for dimension in dimensions:
            decomposition = mix_rate_decomposition(
                before, after, dimension, numerator, denominator
            )
            for row in decomposition["segments"].itertuples(index=False):
                weight = float(row.weight_before)
                rate_before = float(row.rate_before)
                relative = (
                    (float(row.rate_after) - rate_before) / rate_before
                    if rate_before
                    else 0.0
                )
                score = (
                    abs(relative) * math.sqrt(weight) if weight >= min_weight else 0.0
                )
                candidates.append(
                    {
                        "dimension": dimension,
                        "segment": row.segment,
                        "contribution": float(row.total_effect),
                        "mix_effect": float(row.mix_effect),
                        "rate_effect": float(row.rate_effect),
                        "before": rate_before,
                        "after": float(row.rate_after),
                        "weight_before": weight,
                        "relative_change": relative,
                        "diagnostic_score": score,
                    }
                )
    candidates.sort(key=lambda item: float(item["diagnostic_score"]), reverse=True)
    return candidates
