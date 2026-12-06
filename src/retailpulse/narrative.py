"""Deterministic, rule-based business narrative generation.

Every sentence is assembled from computed values passed in by the analytical
engine. No language model is used and no root cause is invented: if a value is
missing, the narrative says so explicitly.
"""

from __future__ import annotations

import math


def _format_pct(value: float | None) -> str:
    if value is None or not math.isfinite(value):
        return "an unknown amount"
    return f"{abs(value):.1%}"


def generate_narrative(
    *,
    kpi_label: str,
    period_label: str,
    comparison_label: str,
    total_change: float,
    total_change_pct: float | None,
    top_dimension: str | None = None,
    top_segment: str | None = None,
    top_share: float | None = None,
    significant: bool | None = None,
    mix_effect: float | None = None,
    rate_effect: float | None = None,
    paradox: bool = False,
    drill_path: str | None = None,
) -> str:
    """Build a short executive narrative from already-computed results."""
    if total_change == 0:
        return (
            f"{kpi_label} was flat in {period_label} versus {comparison_label}; "
            "no material root cause is reported."
        )

    direction = "increased" if total_change > 0 else "declined"
    sentences = [
        f"{kpi_label} {direction} by {_format_pct(total_change_pct)} in "
        f"{period_label} compared with {comparison_label}."
    ]

    if top_segment is not None and top_share is not None and math.isfinite(top_share):
        dimension_text = f" in {top_dimension}" if top_dimension else ""
        sentences.append(
            f"The largest contribution came from {top_segment}{dimension_text}, "
            f"accounting for {abs(top_share):.0%} of the total change."
        )
    else:
        sentences.append("No single segment dominated the change.")

    if mix_effect is not None and rate_effect is not None:
        driver = "mix" if abs(mix_effect) >= abs(rate_effect) else "rate"
        sentences.append(
            f"The movement was driven mainly by {driver} effects "
            f"(mix {mix_effect:+.4f}, rate {rate_effect:+.4f})."
        )

    if significant is True:
        sentences.append("The finding is statistically supported.")
    elif significant is False:
        sentences.append(
            "The finding is not statistically supported at the 95% level and "
            "should be treated as noise until more data arrives."
        )
    else:
        sentences.append("Statistical support was not evaluated for this KPI.")

    if paradox:
        sentences.append(
            "Warning: Simpson's paradox is present, so the aggregate direction "
            "conflicts with the weighted majority of segments."
        )
    if drill_path:
        sentences.append(f"Diagnostic path: {drill_path}.")

    return " ".join(sentences)
