"""Interactive metric autopsy engine shared by the Streamlit application.

Works on the processed cube, so the same code path can slice any date range and
any subset of dimensions without re-reading raw data. Segment ranking uses the
same specificity-weighted score as the incident benchmark.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from retailpulse import config
from retailpulse.decomposition import mix_rate_decomposition
from retailpulse.drilldown import format_path, greedy_drilldown
from retailpulse.narrative import generate_narrative
from retailpulse.ranking import rank_candidates
from retailpulse.shapley import shapley_attribution
from retailpulse.significance import bootstrap_ci_diff, summarize_ratio_test
from retailpulse.simpson import detect_simpson

ADDITIVE_KPIS = {"revenue", "orders", "items"}


def period_slice(cube: pd.DataFrame, start, end) -> pd.DataFrame:
    mask = (pd.to_datetime(cube["date"]) >= pd.Timestamp(start)) & (
        pd.to_datetime(cube["date"]) <= pd.Timestamp(end)
    )
    return cube.loc[mask].copy()


def _scale(before: pd.DataFrame, after: pd.DataFrame) -> float:
    before_days = pd.to_datetime(before["date"]).nunique()
    after_days = pd.to_datetime(after["date"]).nunique()
    if before_days == 0:
        return 1.0
    return after_days / before_days


def _daily(frame: pd.DataFrame, column: str) -> np.ndarray:
    grouped = frame.groupby(pd.to_datetime(frame["date"]).dt.normalize())[column].sum()
    return grouped.to_numpy(dtype="float64")


def _daily_ratio(frame: pd.DataFrame, numerator: str, denominator: str) -> np.ndarray:
    grouped = frame.groupby(pd.to_datetime(frame["date"]).dt.normalize())[
        [numerator, denominator]
    ].sum()
    ratio = grouped[numerator] / grouped[denominator].replace(0, np.nan)
    return ratio.dropna().to_numpy(dtype="float64")


def run_autopsy(
    cube: pd.DataFrame,
    kpi: str,
    after: tuple[str, str],
    before: tuple[str, str],
    dimensions: list[str],
) -> dict[str, object]:
    """Full diagnostic stack for one KPI and one comparison."""
    after_frame = period_slice(cube, *after)
    before_frame = period_slice(cube, *before)
    if after_frame.empty or before_frame.empty:
        raise ValueError("Both comparison windows must contain data.")
    scale = _scale(before_frame, after_frame)
    label_after = f"{after[0]} to {after[1]}"
    label_before = f"{before[0]} to {before[1]}"

    if kpi in ADDITIVE_KPIS:
        scaled_before = before_frame.copy()
        scaled_before[kpi] = scaled_before[kpi] * scale
        total_before = float(scaled_before[kpi].sum())
        total_after = float(after_frame[kpi].sum())
        candidates = rank_candidates(
            scaled_before, after_frame, kpi, dimensions, additive=True
        )
        shapley = shapley_attribution(scaled_before, after_frame, dimensions, kpi)
        shapley_rows = [
            {
                "dimension": row.dimension,
                "raw_shapley": float(row.raw_shapley),
                "attributed_change": float(row.attributed_change),
                "share_of_change": (
                    None if pd.isna(row.share_of_change) else float(row.share_of_change)
                ),
            }
            for row in shapley.itertuples(index=False)
        ]
        drill = greedy_drilldown(scaled_before, after_frame, dimensions, kpi)
        significance = bootstrap_ci_diff(
            _daily(after_frame, kpi), _daily(scaled_before, kpi), n_boot=1500
        )
        significance["test"] = "bootstrap_ci_daily_mean"
        significance["sample_size_warning"] = bool(
            min(len(_daily(after_frame, kpi)), len(_daily(scaled_before, kpi))) < 14
        )
        simpson_flags: list[dict[str, object]] = []
        waterfall = _additive_waterfall(candidates, total_before, total_after)
        mix_rate: list[dict[str, object]] = []
    else:
        numerator, denominator = config.RATIO_KPIS[kpi]
        total_before = (
            float(before_frame[numerator].sum() / before_frame[denominator].sum())
            if before_frame[denominator].sum()
            else float("nan")
        )
        total_after = (
            float(after_frame[numerator].sum() / after_frame[denominator].sum())
            if after_frame[denominator].sum()
            else float("nan")
        )
        candidates = rank_candidates(
            before_frame,
            after_frame,
            kpi,
            dimensions,
            additive=False,
            numerator=numerator,
            denominator=denominator,
        )
        shapley_rows = []
        drill = {"path": [], "explained_share": 0.0, "stopped_reason": "ratio_kpi"}
        if kpi == "cancellation_rate":
            significance = summarize_ratio_test(
                after_frame, before_frame, numerator, denominator
            )
            significance["test"] = "two_proportion_z"
        else:
            significance = bootstrap_ci_diff(
                _daily_ratio(after_frame, numerator, denominator),
                _daily_ratio(before_frame, numerator, denominator),
                n_boot=1500,
            )
            significance["test"] = "bootstrap_ci_daily_ratio"
            significance["sample_size_warning"] = bool(
                min(
                    len(_daily_ratio(after_frame, numerator, denominator)),
                    len(_daily_ratio(before_frame, numerator, denominator)),
                )
                < 14
            )
        simpson_flags = []
        mix_rate = []
        for dimension in dimensions:
            decomposition = mix_rate_decomposition(
                before_frame, after_frame, dimension, numerator, denominator
            )
            mix_rate.append(
                {
                    "dimension": dimension,
                    "mix_effect": float(decomposition["mix_effect"]),
                    "rate_effect": float(decomposition["rate_effect"]),
                    "total_change": float(decomposition["total_change"]),
                }
            )
            flag = detect_simpson(
                before_frame, after_frame, dimension, numerator, denominator
            )
            if flag["is_paradox"]:
                simpson_flags.append(
                    {
                        "dimension": dimension,
                        "warning": flag["warning"],
                        "opposite_weight_share": flag["opposite_weight_share"],
                    }
                )
        waterfall = None

    change = total_after - total_before
    pct_change = change / total_before if total_before not in (0, None) else None
    top = candidates[0] if candidates else None
    drill_path = format_path(drill, config.DIMENSIONS)
    primary_mix = (
        max(
            mix_rate,
            key=lambda row: abs(float(row["mix_effect"])) + abs(float(row["rate_effect"])),
        )
        if mix_rate
        else None
    )
    narrative = generate_narrative(
        kpi_label=config.KPI_LABELS.get(kpi, kpi),
        period_label=label_after,
        comparison_label=label_before,
        total_change=change,
        total_change_pct=pct_change,
        top_dimension=config.DIMENSIONS.get(str(top["dimension"])) if top else None,
        top_segment=str(top["segment"]) if top else None,
        top_share=(
            float(top["contribution"]) / change if top and change != 0 else None
        ),
        significant=bool(significance.get("significant", False)),
        mix_effect=float(primary_mix["mix_effect"]) if primary_mix else None,
        rate_effect=float(primary_mix["rate_effect"]) if primary_mix else None,
        paradox=bool(simpson_flags),
        drill_path=drill_path if drill["path"] else None,
    )

    return {
        "kpi": kpi,
        "kpi_label": config.KPI_LABELS.get(kpi, kpi),
        "after_label": label_after,
        "before_label": label_before,
        "total_before": total_before,
        "total_after": total_after,
        "change": change,
        "pct_change": pct_change,
        "scale": scale,
        "candidates": candidates,
        "shapley": shapley_rows,
        "drilldown": drill,
        "drill_path": drill_path,
        "simpson": simpson_flags,
        "significance": significance,
        "waterfall": waterfall,
        "mix_rate": mix_rate,
        "narrative": narrative,
        "after_rows": int(len(after_frame)),
        "before_rows": int(len(before_frame)),
    }


def _additive_waterfall(
    candidates: list[dict[str, object]], total_before: float, total_after: float
) -> list[dict[str, object]]:
    """Build a waterfall from a single dimension.

    Contributions from different dimensions are separate partitions of the same
    total, so mixing them would double count. The waterfall therefore uses the
    dimension of the top-ranked candidate and puts every remaining segment of
    that dimension into an explicit ``Other segments`` step, which keeps the
    bridge exact.
    """
    steps = [{"label": "Before", "value": total_before, "kind": "total"}]
    if not candidates:
        steps.append({"label": "After", "value": total_after, "kind": "total"})
        return steps
    primary_dimension = candidates[0]["dimension"]
    primary = [item for item in candidates if item["dimension"] == primary_dimension]
    top = primary[:8]
    other = sum(float(item["contribution"]) for item in primary[8:])
    for item in top:
        steps.append(
            {
                "label": f"{item['segment']}",
                "value": float(item["contribution"]),
                "kind": "delta",
            }
        )
    if abs(other) > 1e-9:
        steps.append({"label": "Other segments", "value": other, "kind": "delta"})
    steps.append({"label": "After", "value": total_after, "kind": "total"})
    return steps
