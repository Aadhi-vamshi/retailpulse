"""Segment ranking for root-cause diagnosis.

Raw contribution alone favours large segments. RetailPulse therefore ranks
segments by the magnitude of their contribution to the aggregate KPI change,
scaled by their business weight::

    score = |segment contribution / aggregate baseline| x sqrt(segment weight)

For ratio KPIs, segment contribution includes BOTH mix and within-segment rate
effects. This is important when a segment's share changes while its own rate
stays constant. The larger of before/after weights is used so newly material
segments are not silently discarded.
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
            aggregate_before = abs(float(decomposition["rate_before"]))
            for row in decomposition["segments"].itertuples(index=False):
                weight_before = float(row.weight_before)
                weight_after = float(row.weight_after)
                weight = max(weight_before, weight_after)
                rate_before = float(row.rate_before)
                rate_after = float(row.rate_after)
                relative_rate_change = (
                    (rate_after - rate_before) / rate_before
                    if rate_before
                    else 0.0
                )
                contribution = float(row.total_effect)
                relative_effect = (
                    contribution / aggregate_before if aggregate_before > 1e-12 else contribution
                )
                score = (
                    abs(relative_effect) * math.sqrt(weight)
                    if weight >= min_weight
                    else 0.0
                )
                candidates.append(
                    {
                        "dimension": dimension,
                        "segment": row.segment,
                        "contribution": contribution,
                        "mix_effect": float(row.mix_effect),
                        "rate_effect": float(row.rate_effect),
                        "before": rate_before,
                        "after": rate_after,
                        "weight_before": weight_before,
                        "weight_after": weight_after,
                        "relative_change": relative_rate_change,
                        "relative_effect": relative_effect,
                        "diagnostic_score": score,
                    }
                )
    candidates.sort(key=lambda item: float(item["diagnostic_score"]), reverse=True)
    return candidates
