"""Greedy diagnostic drill-down.

Starting from the whole business, repeatedly pick the dimension/segment that
explains the largest share of the change in the direction of the movement, then
restrict the analysis to that segment. Stop when the path explains at least the
target share of the change or the maximum depth is reached.
"""

from __future__ import annotations

import pandas as pd

from retailpulse.decomposition import additive_decomposition


def greedy_drilldown(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimensions: list[str],
    value_column: str,
    *,
    threshold: float = 0.60,
    max_depth: int = 3,
) -> dict[str, object]:
    """Return a readable diagnostic path with cumulative explained share."""
    total_change = float(after[value_column].sum() - before[value_column].sum())
    if total_change == 0:
        return {
            "path": [],
            "explained_share": 0.0,
            "total_change": 0.0,
            "stopped_reason": "no_change",
        }

    direction = 1.0 if total_change > 0 else -1.0
    remaining = list(dimensions)
    current_before = before
    current_after = after
    path: list[dict[str, object]] = []
    stopped_reason = "max_depth"

    for _depth in range(max_depth):
        best: dict[str, object] | None = None
        for dimension in remaining:
            contributions = additive_decomposition(
                current_before, current_after, dimension, value_column
            )
            signed = contributions[contributions["delta"] * direction > 0]
            if signed.empty:
                continue
            row = signed.iloc[signed["delta"].abs().argmax()]
            segment_share = float(row["delta"]) / total_change
            if best is None or segment_share > float(best["segment_share"]):
                best = {
                    "dimension": dimension,
                    "segment": row["segment"],
                    "segment_delta": float(row["delta"]),
                    "segment_share": segment_share,
                }
        if best is None:
            stopped_reason = "no_positive_contribution"
            break

        dimension = str(best["dimension"])
        segment = best["segment"]
        current_before = current_before[current_before[dimension] == segment]
        current_after = current_after[current_after[dimension] == segment]
        cumulative = float(
            current_after[value_column].sum() - current_before[value_column].sum()
        ) / total_change
        path.append(
            {
                **best,
                "depth": len(path) + 1,
                "cumulative_share": cumulative,
                "orders_before": int(len(current_before)),
                "orders_after": int(len(current_after)),
            }
        )
        remaining.remove(dimension)
        if cumulative >= threshold:
            stopped_reason = "threshold_reached"
            break
        if not remaining:
            stopped_reason = "dimensions_exhausted"
            break

    explained = float(path[-1]["cumulative_share"]) if path else 0.0
    return {
        "path": path,
        "explained_share": explained,
        "total_change": total_change,
        "stopped_reason": stopped_reason,
    }


def format_path(result: dict[str, object], labels: dict[str, str] | None = None) -> str:
    """Render the drill-down path as a human-readable chain."""
    labels = labels or {}
    steps = []
    for step in result["path"]:
        dimension = str(step["dimension"])
        steps.append(f"{labels.get(dimension, dimension)} = {step['segment']}")
    if not steps:
        return "No diagnostic path could be built."
    return " -> ".join(steps) + f" (explains {float(result['explained_share']):.0%} of the change)"
