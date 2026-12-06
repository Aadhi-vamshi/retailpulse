"""Diagnostic engine evaluation on controlled incidents.

Each incident is injected into the real Olist order fact, then diagnosed with the
*same* decomposition, Shapley, drill-down, Simpson and significance code used for
observed business data.

To avoid confounding the injected effect with seasonality, the comparison window
is a weekday-matched expected frame built from the previous four weeks: for every
day in the incident window, the expected value is the mean of the same weekday in
the four preceding weeks. Results are written to JSON for the Streamlit benchmark
page. Nothing here hardcodes an accuracy target.
"""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd

from retailpulse import config
from retailpulse.drilldown import format_path, greedy_drilldown
from retailpulse.incidents import (
    INCIDENTS,
    IncidentSpec,
    build_ground_truth,
    inject_logistics_failure,
    inject_mix_shift,
    inject_payment_outage,
    load_order_fact,
)
from retailpulse.narrative import generate_narrative
from retailpulse.ranking import rank_candidates
from retailpulse.shapley import shapley_attribution
from retailpulse.significance import bootstrap_ci_diff, bootstrap_ci_paired_ratio
from retailpulse.simpson import detect_simpson

ADDITIVE_KPIS = {"revenue", "orders", "items"}
BASELINE_DAYS = 28
CONTROL_WINDOWS = [
    ("2017-09-05", "2017-09-11"),
    ("2017-10-10", "2017-10-16"),
    ("2018-01-10", "2018-01-16"),
    ("2018-07-17", "2018-07-23"),
]
INJECTORS = {
    "payment_outage": inject_payment_outage,
    "product_mix_shift": inject_mix_shift,
    "logistics_failure": inject_logistics_failure,
}

# Order-level frames expose different column names than the aggregated cube.
ORDER_RATIO_COLUMNS = {
    "average_order_value": ("revenue", "valid_order"),
    "cancellation_rate": ("cancelled", "orders"),
}


def _ratio_columns(kpi: str) -> tuple[str, str]:
    return ORDER_RATIO_COLUMNS.get(kpi, config.RATIO_KPIS[kpi])


def _slice(frame: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    mask = (frame["purchase_date"] >= pd.Timestamp(start)) & (
        frame["purchase_date"] <= pd.Timestamp(end)
    )
    return frame.loc[mask].copy()


def previous_window(start: str, end: str, days: int = BASELINE_DAYS) -> tuple[str, str]:
    end_ts = pd.Timestamp(start) - timedelta(days=1)
    start_ts = end_ts - timedelta(days=days - 1)
    return start_ts.strftime("%Y-%m-%d"), end_ts.strftime("%Y-%m-%d")


def weekday_expected(
    before: pd.DataFrame,
    after: pd.DataFrame,
    dimensions: list[str],
    value_columns: list[str],
) -> pd.DataFrame:
    """Build a weekday-matched expected frame from the previous four weeks."""
    if before.empty:
        return before.copy()
    working = before.copy()
    daily = (
        working.groupby(["purchase_date", *dimensions], observed=True)[value_columns]
        .sum()
        .reset_index()
    )
    daily["weekday"] = daily["purchase_date"].dt.day_of_week
    counts = daily.groupby("weekday")["purchase_date"].nunique().rename("n_weeks")
    aggregated = (
        daily.groupby(["weekday", *dimensions], observed=True)[value_columns]
        .sum()
        .reset_index()
        .merge(counts, on="weekday", how="left")
    )
    for column in value_columns:
        aggregated[column] = aggregated[column] / aggregated["n_weeks"]
    aggregated = aggregated.drop(columns=["n_weeks"])
    dates = after[["purchase_date"]].drop_duplicates().copy()
    dates["weekday"] = dates["purchase_date"].dt.day_of_week
    return dates.merge(aggregated, on="weekday", how="inner")


def _daily_sum(frame: pd.DataFrame, column: str) -> np.ndarray:
    grouped = frame.groupby(frame["purchase_date"].dt.normalize())[column].sum()
    return grouped.to_numpy(dtype="float64")


def _daily_ratio(frame: pd.DataFrame, numerator: str, denominator: str) -> np.ndarray:
    grouped = frame.groupby(frame["purchase_date"].dt.normalize())[
        [numerator, denominator]
    ].sum()
    ratio = grouped[numerator] / grouped[denominator].replace(0, np.nan)
    return ratio.dropna().to_numpy(dtype="float64")


def _paired_daily_components(
    after: pd.DataFrame,
    before: pd.DataFrame,
    numerator: str,
    denominator: str,
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Align numerator/denominator totals by date before paired resampling."""
    columns = [numerator, denominator]
    after_daily = (
        after.groupby(after["purchase_date"].dt.normalize())[columns]
        .sum()
        .rename(columns={numerator: "after_num", denominator: "after_den"})
    )
    before_daily = (
        before.groupby(before["purchase_date"].dt.normalize())[columns]
        .sum()
        .rename(columns={numerator: "before_num", denominator: "before_den"})
    )
    aligned = after_daily.join(before_daily, how="inner")
    return tuple(
        aligned[column].to_numpy(dtype="float64")
        for column in ("after_num", "after_den", "before_num", "before_den")
    )


def _matches(candidate: dict[str, object], causes: list[dict[str, object]]) -> bool:
    for cause in causes:
        if candidate["dimension"] != cause["dimension"]:
            continue
        segment = cause.get("segment")
        if segment is None or candidate["segment"] == segment:
            return True
    return False


def diagnose(
    before: pd.DataFrame,
    after: pd.DataFrame,
    kpi: str,
    *,
    before_label: str,
    after_label: str,
) -> dict[str, object]:
    """Run the full diagnostic stack for one KPI comparison.

    ``before`` is the weekday-matched expected frame, not a raw historical block.
    """
    dimensions = list(config.CUBE_DIMENSIONS)
    additive = kpi in ADDITIVE_KPIS

    if additive:
        numerator = denominator = None
        total_before = float(before[kpi].sum())
        total_after = float(after[kpi].sum())
        candidates = rank_candidates(before, after, kpi, dimensions, additive=True)
        shapley_frame = shapley_attribution(before, after, dimensions, kpi)
        shapley = [
            {
                "dimension": row.dimension,
                "raw_shapley": float(row.raw_shapley),
                "attributed_change": float(row.attributed_change),
                "share_of_change": (
                    None if pd.isna(row.share_of_change) else float(row.share_of_change)
                ),
            }
            for row in shapley_frame.itertuples(index=False)
        ]
        significance = bootstrap_ci_diff(
            _daily_sum(after, kpi), _daily_sum(before, kpi), n_boot=1500
        )
        significance["test"] = "bootstrap_ci_daily_mean"
        significance["sample_size_warning"] = bool(
            min(len(_daily_sum(after, kpi)), len(_daily_sum(before, kpi))) < 14
        )
        drill = greedy_drilldown(before, after, dimensions, kpi)
        simpson = None
    else:
        numerator, denominator = _ratio_columns(kpi)
        total_before = (
            float(before[numerator].sum() / before[denominator].sum())
            if before[denominator].sum()
            else float("nan")
        )
        total_after = (
            float(after[numerator].sum() / after[denominator].sum())
            if after[denominator].sum()
            else float("nan")
        )
        candidates = rank_candidates(
            before,
            after,
            kpi,
            dimensions,
            additive=False,
            numerator=numerator,
            denominator=denominator,
        )
        shapley = None
        paired_components = _paired_daily_components(
            after, before, numerator, denominator
        )
        significance = bootstrap_ci_paired_ratio(
            *paired_components,
            n_boot=1500,
        )
        significance["test"] = "bootstrap_ci_paired_ratio_of_sums"
        significance["sample_size_warning"] = bool(significance["n_pairs"] < 14)
        drill = {"path": [], "explained_share": 0.0, "stopped_reason": "ratio_kpi"}
        simpson = detect_simpson(before, after, "customer_state", numerator, denominator)
        simpson = {key: value for key, value in simpson.items() if key != "segments"}

    change = total_after - total_before
    pct_change = change / total_before if total_before else None
    top = candidates[0] if candidates else None
    drill_path = format_path(drill, config.DIMENSIONS)
    narrative = generate_narrative(
        kpi_label=config.KPI_LABELS.get(kpi, kpi),
        period_label=after_label,
        comparison_label=before_label,
        total_change=change,
        total_change_pct=pct_change,
        top_dimension=config.DIMENSIONS.get(str(top["dimension"])) if top else None,
        top_segment=str(top["segment"]) if top else None,
        top_share=(
            float(top["contribution"]) / change if top and change != 0 else None
        ),
        significant=bool(significance.get("significant", False)),
        paradox=bool(simpson["is_paradox"]) if simpson else False,
        drill_path=drill_path if drill["path"] else None,
    )

    return {
        "kpi": kpi,
        "kpi_label": config.KPI_LABELS.get(kpi, kpi),
        "before_window": before_label,
        "after_window": after_label,
        "total_before": total_before,
        "total_after": total_after,
        "change": change,
        "pct_change": pct_change,
        "candidates": candidates[:12],
        "shapley": shapley,
        "simpson": simpson,
        "significance": significance,
        "drilldown": drill,
        "drill_path": drill_path,
        "narrative": narrative,
    }


def _direction_matches(change: float, expected: str) -> bool:
    if expected == "decline":
        return change < 0
    if expected == "increase":
        return change > 0
    return True


def _expected_for_kpi(before_raw: pd.DataFrame, after: pd.DataFrame, kpi: str) -> pd.DataFrame:
    dimensions = list(config.CUBE_DIMENSIONS)
    if kpi in ADDITIVE_KPIS:
        value_columns = [kpi]
    else:
        numerator, denominator = _ratio_columns(kpi)
        value_columns = [numerator, denominator]
    return weekday_expected(before_raw, after, dimensions, value_columns)


def evaluate_run(
    frame: pd.DataFrame, spec: IncidentSpec, severity: float
) -> dict[str, object]:
    simulated, ground_truth = INJECTORS[spec.incident_id](frame, severity)
    after = _slice(simulated, spec.start, spec.end)
    before_start, before_end = previous_window(spec.start, spec.end)
    before_raw = _slice(simulated, before_start, before_end)
    expected = _expected_for_kpi(before_raw, after, spec.kpi)
    diagnosis = diagnose(
        expected,
        after,
        spec.kpi,
        before_label=f"weekday baseline {before_start} to {before_end}",
        after_label=f"{spec.start} to {spec.end}",
    )
    causes = ground_truth["causes"]
    top1 = bool(diagnosis["candidates"] and _matches(diagnosis["candidates"][0], causes))
    top3 = any(_matches(candidate, causes) for candidate in diagnosis["candidates"][:3])
    significant = bool(diagnosis["significance"].get("significant", False))
    detected = significant and _direction_matches(
        float(diagnosis["change"]), str(ground_truth["expected_direction"])
    )
    return {
        "incident_id": spec.incident_id,
        "label": spec.label,
        "severity": severity,
        "ground_truth": ground_truth,
        "diagnosis": diagnosis,
        "top1": top1,
        "top3": top3,
        "detected": detected,
        "direction_correct": _direction_matches(
            float(diagnosis["change"]), str(ground_truth["expected_direction"])
        ),
    }


def _control_false_positives(frame: pd.DataFrame) -> list[dict[str, object]]:
    outcomes = []
    for start, end in CONTROL_WINDOWS:
        after = _slice(frame, start, end)
        before_start, before_end = previous_window(start, end)
        before_raw = _slice(frame, before_start, before_end)
        expected = _expected_for_kpi(before_raw, after, "revenue")
        diagnosis = diagnose(
            expected,
            after,
            "revenue",
            before_label=f"weekday baseline {before_start} to {before_end}",
            after_label=f"{start} to {end}",
        )
        flagged = bool(diagnosis["significance"].get("significant", False)) and abs(
            float(diagnosis["pct_change"] or 0)
        ) >= 0.02
        outcomes.append(
            {
                "window": f"{start} to {end}",
                "pct_change": diagnosis["pct_change"],
                "significant": diagnosis["significance"].get("significant"),
                "flagged": flagged,
            }
        )
    return outcomes


def _jsonable(value):
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(item) for item in value]
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.floating):
        return None if not np.isfinite(value) else float(value)
    if isinstance(value, np.bool_):
        return bool(value)
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def run_benchmark(con=None) -> dict[str, object]:
    owns_connection = con is None
    if con is None:
        import duckdb

        con = duckdb.connect(str(config.DB_PATH), read_only=True)
    try:
        frame = load_order_fact(con)
    finally:
        if owns_connection:
            con.close()

    runs = []
    for spec in INCIDENTS:
        for severity in spec.severities:
            runs.append(evaluate_run(frame, spec, severity))

    controls = _control_false_positives(frame)
    flagged_controls = sum(1 for control in controls if control["flagged"])

    top1_accuracy = sum(1 for run in runs if run["top1"]) / len(runs)
    top3_accuracy = sum(1 for run in runs if run["top3"]) / len(runs)
    detection_rate = sum(1 for run in runs if run["detected"]) / len(runs)
    true_positives = sum(1 for run in runs if run["detected"])
    false_positives = flagged_controls
    precision = (
        true_positives / (true_positives + false_positives)
        if true_positives + false_positives
        else 0.0
    )
    false_positive_rate = flagged_controls / len(controls) if controls else 0.0

    by_severity = {}
    for severity in (0.10, 0.20, 0.40):
        subset = [run for run in runs if abs(run["severity"] - severity) < 1e-9]
        by_severity[f"{severity:.0%}"] = {
            "top1_accuracy": sum(1 for run in subset if run["top1"]) / len(subset),
            "top3_accuracy": sum(1 for run in subset if run["top3"]) / len(subset),
            "detection_rate": sum(1 for run in subset if run["detected"]) / len(subset),
        }

    result = {
        "seed": 42,
        "generated_at": pd.Timestamp.now(tz="UTC").isoformat(),
        "ground_truth": build_ground_truth(),
        "runs": runs,
        "controls": controls,
        "summary": {
            "top1_accuracy": top1_accuracy,
            "top3_accuracy": top3_accuracy,
            "detection_rate": detection_rate,
            "precision": precision,
            "recall": detection_rate,
            "false_positive_rate": false_positive_rate,
            "control_windows": len(controls),
            "flagged_controls": flagged_controls,
            "by_severity": by_severity,
        },
    }
    return _jsonable(result)


def write_benchmark(path: Path = config.INCIDENT_RESULTS_PATH) -> dict[str, object]:
    result = run_benchmark()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


if __name__ == "__main__":
    payload = write_benchmark()
    print(json.dumps(payload["summary"], indent=2))
