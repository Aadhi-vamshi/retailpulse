"""Deterministic narrative generation."""

from __future__ import annotations

from retailpulse.narrative import generate_narrative


def _base(**overrides):
    payload = {
        "kpi_label": "Revenue (BRL)",
        "period_label": "2018-02-01 to 2018-02-07",
        "comparison_label": "2018-01-04 to 2018-01-31",
        "total_change": -10000.0,
        "total_change_pct": -0.12,
        "top_dimension": "Payment Type",
        "top_segment": "credit_card",
        "top_share": 0.8,
        "significant": True,
    }
    payload.update(overrides)
    return payload


def test_narrative_is_deterministic():
    first = generate_narrative(**_base())
    second = generate_narrative(**_base())
    assert first == second


def test_narrative_reports_direction_and_top_segment():
    text = generate_narrative(**_base())
    assert "declined" in text
    assert "12.0%" in text
    assert "credit_card" in text
    assert "Payment Type" in text


def test_flat_change_is_reported_without_cause():
    text = generate_narrative(**_base(total_change=0.0, total_change_pct=0.0))
    assert "flat" in text
    assert "no material root cause" in text


def test_narrative_flags_missing_statistical_support():
    text = generate_narrative(**_base(significant=False))
    assert "not statistically supported" in text


def test_narrative_reports_simpson_and_drill_path():
    text = generate_narrative(
        **_base(paradox=True, drill_path="Payment Type = credit_card (explains 80% of the change)")
    )
    assert "Simpson" in text
    assert "Diagnostic path" in text


def test_narrative_handles_missing_top_segment():
    text = generate_narrative(**_base(top_segment=None, top_share=None))
    assert "No single segment dominated" in text


def test_narrative_reports_mix_vs_rate():
    text = generate_narrative(**_base(mix_effect=0.5, rate_effect=-2.0))
    assert "rate effects" in text
