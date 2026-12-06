"""End-to-end diagnostic evaluation on a synthetic incident fact."""

from __future__ import annotations

import pytest

from retailpulse.evaluation import evaluate_run
from retailpulse.incidents import INCIDENTS


def test_evaluate_run_returns_a_complete_diagnosis(incident_fact_frame):
    spec = INCIDENTS[0]
    result = evaluate_run(incident_fact_frame, spec, 0.40)
    diagnosis = result["diagnosis"]
    assert result["incident_id"] == "payment_outage"
    assert result["ground_truth"]["expected_direction"] == "decline"
    assert result["direction_correct"] is True
    assert diagnosis["candidates"]
    assert diagnosis["narrative"]
    assert diagnosis["significance"]["test"] == "bootstrap_ci_daily_mean"
    assert diagnosis["total_after"] < diagnosis["total_before"]
    assert diagnosis["pct_change"] < 0


def test_evaluate_run_flags_top_candidate_structure(incident_fact_frame):
    spec = INCIDENTS[0]
    result = evaluate_run(incident_fact_frame, spec, 0.40)
    top = result["diagnosis"]["candidates"][0]
    for key in ("dimension", "segment", "contribution", "diagnostic_score"):
        assert key in top
    assert isinstance(result["top1"], bool)
    assert isinstance(result["top3"], bool)
    assert isinstance(result["detected"], bool)


def test_ratio_incident_runs_through_mix_rate_path(incident_fact_frame):
    spec = INCIDENTS[1]
    result = evaluate_run(incident_fact_frame, spec, 0.40)
    diagnosis = result["diagnosis"]
    assert diagnosis["shapley"] is None
    assert diagnosis["candidates"]
    assert diagnosis["significance"]["test"] in {
        "bootstrap_ci_daily_ratio",
        "two_proportion_z",
    }
    assert result["ground_truth"]["causes"][0]["dimension"] == "product_category"


def test_cancellation_incident_uses_paired_daily_inference(incident_fact_frame):
    result = evaluate_run(incident_fact_frame, INCIDENTS[2], 0.40)
    significance = result["diagnosis"]["significance"]
    assert significance["test"] == "bootstrap_ci_paired_ratio_of_sums"
    assert significance["n_pairs"] > 0


def test_invalid_kpi_raises(incident_fact_frame):
    from retailpulse.evaluation import diagnose

    with pytest.raises((KeyError, ValueError)):
        diagnose(
            incident_fact_frame,
            incident_fact_frame,
            "not_a_kpi",
            before_label="a",
            after_label="b",
        )
