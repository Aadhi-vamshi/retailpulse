"""Anomaly detection on top of the baseline engine."""

from __future__ import annotations

import numpy as np
import pandas as pd

DEFAULT_THRESHOLD = 3.0


def severity_from_z(z_score: float, pct_deviation: float | None = None) -> str:
    """Map a robust z-score to a business severity label."""
    magnitude = abs(z_score)
    pct = abs(pct_deviation) if pct_deviation is not None and np.isfinite(pct_deviation) else 0.0
    if magnitude >= 5 or pct >= 0.75:
        return "critical"
    if magnitude >= 4 or pct >= 0.50:
        return "high"
    if magnitude >= 3 or pct >= 0.30:
        return "medium"
    return "normal"


def detect_anomalies(
    baseline: pd.DataFrame,
    kpi: str,
    *,
    threshold: float = DEFAULT_THRESHOLD,
) -> pd.DataFrame:
    """Return one row per flagged anomaly with an explanation.

    A date is an anomaly only when the robust z-score exceeds the threshold in
    absolute value *and* the expected baseline exists. Ordinary noise is left
    alone: the threshold is deliberately conservative.
    """
    required = {"date", "actual", "expected", "residual", "robust_z"}
    missing = required.difference(baseline.columns)
    if missing:
        raise ValueError(f"Baseline frame missing columns: {sorted(missing)}")

    frame = baseline.copy()
    expected_values = frame["expected"].to_numpy(dtype="float64")
    residual_values = frame["residual"].to_numpy(dtype="float64")
    pct_deviation = np.full_like(residual_values, np.nan)
    nonzero = np.abs(expected_values) > 1e-12
    pct_deviation[nonzero] = residual_values[nonzero] / np.abs(expected_values[nonzero])
    frame["pct_deviation"] = pct_deviation
    frame["abs_deviation"] = frame["residual"].abs()
    frame["is_anomaly"] = frame["robust_z"].abs() >= threshold
    frame["is_anomaly"] &= frame["expected"].notna()
    flagged = frame[frame["is_anomaly"]].copy()
    flagged["kpi"] = kpi
    flagged["severity"] = [
        severity_from_z(z, pct)
        for z, pct in zip(flagged["robust_z"], flagged["pct_deviation"], strict=True)
    ]
    flagged["direction"] = np.where(flagged["residual"] >= 0, "above", "below")
    flagged["explanation"] = [
        (
            f"{kpi} was {direction} the same-weekday baseline by "
            f"{abs(pct):.1%} ({actual:,.2f} vs expected {expected:,.2f}); "
            f"robust z = {z:.2f}, severity {severity}."
        )
        for direction, pct, actual, expected, z, severity in zip(
            flagged["direction"],
            flagged["pct_deviation"],
            flagged["actual"],
            flagged["expected"],
            flagged["robust_z"],
            flagged["severity"],
            strict=True,
        )
    ]
    columns = [
        "kpi",
        "date",
        "actual",
        "expected",
        "abs_deviation",
        "pct_deviation",
        "robust_z",
        "severity",
        "direction",
        "explanation",
    ]
    return flagged[columns].sort_values("date").reset_index(drop=True)


def summarize_anomalies(flagged: pd.DataFrame) -> dict[str, object]:
    """Compact summary used by the executive page."""
    if flagged.empty:
        return {"count": 0, "by_severity": {}, "latest": None}
    by_severity = flagged["severity"].value_counts().to_dict()
    latest = flagged.sort_values("date").iloc[-1]
    return {
        "count": int(len(flagged)),
        "by_severity": {str(key): int(value) for key, value in by_severity.items()},
        "latest": {
            "date": str(pd.Timestamp(latest["date"]).date()),
            "severity": str(latest["severity"]),
            "direction": str(latest["direction"]),
            "explanation": str(latest["explanation"]),
        },
    }
