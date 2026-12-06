"""Controlled incident injection."""

from __future__ import annotations

import pandas as pd

from retailpulse.incidents import (
    INCIDENTS,
    inject_logistics_failure,
    inject_mix_shift,
    inject_payment_outage,
)


def test_incident_specs_are_complete():
    assert len(INCIDENTS) == 3
    for spec in INCIDENTS:
        assert spec.severities == (0.10, 0.20, 0.40)
        assert spec.start <= spec.end
        assert spec.kpi


def test_payment_outage_is_reproducible(incident_fact_frame):
    first_frame, first_truth = inject_payment_outage(incident_fact_frame, 0.40)
    second_frame, second_truth = inject_payment_outage(incident_fact_frame, 0.40)
    pd.testing.assert_frame_equal(first_frame, second_frame)
    assert first_truth == second_truth
    assert first_truth["expected_direction"] == "decline"
    assert first_truth["causes"][0] == {"dimension": "payment_type", "segment": "credit_card"}


def test_payment_outage_removes_the_reported_number(incident_fact_frame):
    simulated, truth = inject_payment_outage(incident_fact_frame, 0.40)
    assert len(incident_fact_frame) - len(simulated) == truth["affected_orders"]
    assert truth["affected_orders"] > 0
    # The original frame must not be mutated.
    assert len(incident_fact_frame) == 212 * 20


def test_mix_shift_adds_low_price_orders(incident_fact_frame):
    simulated, truth = inject_mix_shift(incident_fact_frame, 0.20)
    added = len(simulated) - len(incident_fact_frame)
    assert added == truth["affected_orders"]
    assert added > 0
    new_rows = simulated[simulated["order_id"].str.contains("-MIX")]
    assert len(new_rows) == added
    assert (new_rows["product_category"] == "bed_bath_table").all()


def test_logistics_failure_cancels_and_delays(incident_fact_frame):
    simulated, truth = inject_logistics_failure(incident_fact_frame, 0.40)
    assert truth["expected_direction"] == "increase"
    cancelled = simulated[simulated["cancelled"] == 1]
    assert not cancelled.empty
    assert (cancelled["revenue"] == 0.0).all()
    assert (cancelled["valid_order"] == 0).all()
    late = simulated[simulated["late_delivery"] == 1]
    assert len(late) == truth["late_orders"]


def test_mix_shift_handles_empty_category():
    empty = pd.DataFrame(
        {
            "order_id": ["a"],
            "purchase_date": pd.to_datetime(["2018-07-01"]),
            "product_category": ["other"],
            "items": [1],
            "revenue": [10.0],
        }
    )
    simulated, truth = inject_mix_shift(empty, 0.40)
    assert len(simulated) == len(empty)
    assert truth["affected_orders"] == 0


def test_severity_is_monotonic(incident_fact_frame):
    _, low = inject_payment_outage(incident_fact_frame, 0.10)
    _, high = inject_payment_outage(incident_fact_frame, 0.40)
    assert high["affected_orders"] > low["affected_orders"]
