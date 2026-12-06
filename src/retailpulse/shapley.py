"""Shapley attribution of a KPI change across analytical dimensions.

Players are the four dimensions (customer state, product category, payment type,
customer type); all 16 subsets are evaluated implicitly through all 24
permutations, which yields the exact Shapley value.

The characteristic function is the total absolute segment-level change captured
by a coalition::

    v(S) = sum over cells of partition(S) of |after_cell - before_cell|

This is a non-degenerate concentration game: a dimension that splits the change
into large, distinct segment movements contributes more than a dimension that
leaves the change as one undifferentiated lump.

Efficiency holds by construction: sum(phi) = v(all) - v(empty). The raw Shapley
values are then used to allocate the *signed* total change, so the reported
attribution reconciles exactly to the KPI movement.
"""

from __future__ import annotations

from itertools import permutations

import numpy as np
import pandas as pd


def _partition_change(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimensions: list[str],
    value_column: str,
) -> float:
    if not dimensions:
        total = float(after[value_column].sum() - before[value_column].sum())
        return abs(total)
    b = before.groupby(dimensions, observed=True)[value_column].sum()
    a = after.groupby(dimensions, observed=True)[value_column].sum()
    index = b.index.union(a.index)
    delta = a.reindex(index).fillna(0.0) - b.reindex(index).fillna(0.0)
    return float(delta.abs().sum())


def shapley_values(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimensions: list[str],
    value_column: str,
) -> dict[str, float]:
    """Exact Shapley values over every permutation of the dimension set."""
    dims = list(dimensions)
    if not dims:
        return {}
    values = dict.fromkeys(dims, 0.0)
    permutations_seen = 0
    for order in permutations(dims):
        coalition: list[str] = []
        previous = _partition_change(before, after, coalition, value_column)
        for dimension in order:
            coalition.append(dimension)
            current = _partition_change(before, after, coalition, value_column)
            values[dimension] += current - previous
            previous = current
        permutations_seen += 1
    return {dimension: value / permutations_seen for dimension, value in values.items()}


def shapley_attribution(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimensions: list[str],
    value_column: str,
) -> pd.DataFrame:
    """Return raw Shapley values plus a signed allocation of the total change."""
    dims = list(dimensions)
    total_change = float(after[value_column].sum() - before[value_column].sum())
    if not dims:
        empty = pd.DataFrame(
            columns=["dimension", "raw_shapley", "attributed_change", "share_of_change"]
        )
        empty.attrs["total_change"] = total_change
        empty.attrs["raw_shapley_sum"] = 0.0
        empty.attrs["efficiency_gap"] = 0.0
        return empty
    raw = shapley_values(before, after, dims, value_column)
    raw_sum = float(sum(raw.values()))
    rows = []
    for dimension in dims:
        allocated = (
            total_change * raw[dimension] / raw_sum if raw_sum > 0 else 0.0
        )
        rows.append(
            {
                "dimension": dimension,
                "raw_shapley": raw[dimension],
                "attributed_change": allocated,
                "share_of_change": (
                    allocated / total_change if total_change != 0 else np.nan
                ),
            }
        )
    frame = pd.DataFrame(rows)
    frame.attrs["total_change"] = total_change
    frame.attrs["raw_shapley_sum"] = raw_sum
    frame.attrs["efficiency_gap"] = raw_sum - _partition_change(
        before, after, dims, value_column
    ) + _partition_change(before, after, [], value_column)
    return frame.sort_values(
        "attributed_change", key=lambda column: column.abs(), ascending=False
    ).reset_index(drop=True)
