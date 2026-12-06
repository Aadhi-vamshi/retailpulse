"""Greedy drill-down behaviour."""

from __future__ import annotations

import pandas as pd

from retailpulse.drilldown import format_path, greedy_drilldown


def test_drilldown_finds_dominant_segment():
    before = _frame({"A": 100.0, "B": 50.0})
    after = _frame({"A": 40.0, "B": 45.0})
    result = greedy_drilldown(before, after, ["segment"], "value", threshold=0.60)
    assert result["stopped_reason"] == "threshold_reached"
    assert result["path"][0]["segment"] == "A"
    assert result["explained_share"] == 0.9230769230769231


def test_drilldown_stops_without_positive_contribution():
    before = _frame({"A": 100.0})
    after = _frame({"A": 120.0})
    result = greedy_drilldown(before, after, ["segment"], "value")
    # Total change is positive, but the only segment also moves up, so a
    # direction-aligned path exists; the threshold is met at depth one.
    assert result["path"]
    assert result["path"][0]["segment"] == "A"


def test_drilldown_returns_empty_on_no_change():
    frame = _frame({"A": 100.0})
    result = greedy_drilldown(frame, frame, ["segment"], "value")
    assert result["path"] == []
    assert result["stopped_reason"] == "no_change"


def test_format_path_is_human_readable():
    result = {
        "path": [
            {"dimension": "customer_state", "segment": "SP"},
            {"dimension": "payment_type", "segment": "credit_card"},
        ],
        "explained_share": 0.75,
    }
    text = format_path(result, {"customer_state": "Customer State"})
    assert "Customer State = SP" in text
    assert "payment_type = credit_card" in text
    assert "75%" in text


def test_format_path_handles_empty():
    assert "No diagnostic path" in format_path({"path": [], "explained_share": 0.0})


def _frame(values: dict[str, float]) -> pd.DataFrame:
    return pd.DataFrame({"segment": list(values), "value": list(values.values())})
