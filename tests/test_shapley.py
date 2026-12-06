"""Shapley attribution invariants."""

from __future__ import annotations

import numpy as np
import pytest

from retailpulse.shapley import shapley_attribution, shapley_values


def test_shapley_efficiency_gap_is_zero(cube_frame):
    before = cube_frame[cube_frame["date"] < "2018-01-15"]
    after = cube_frame[cube_frame["date"] >= "2018-01-15"]
    frame = shapley_attribution(
        before, after, ["customer_state", "product_category"], "revenue"
    )
    assert frame.attrs["efficiency_gap"] == pytest.approx(0.0, abs=1e-6)


def test_shapley_allocation_reconciles_to_total_change(cube_frame):
    before = cube_frame[cube_frame["date"] < "2018-01-15"]
    after = cube_frame[cube_frame["date"] >= "2018-01-15"]
    frame = shapley_attribution(
        before, after, ["customer_state", "product_category", "payment_type"], "revenue"
    )
    total_change = float(after["revenue"].sum() - before["revenue"].sum())
    assert frame["attributed_change"].sum() == pytest.approx(total_change, abs=1e-6)
    assert (frame["raw_shapley"] >= -1e-9).all()


def test_shapley_values_are_non_negative():
    before = _frame({"A": 10.0, "B": 20.0})
    after = _frame({"A": 30.0, "B": 5.0})
    values = shapley_values(before, after, ["segment"], "value")
    assert values["segment"] >= 0.0


def test_shapley_handles_no_dimensions(cube_frame):
    before = cube_frame[cube_frame["date"] < "2018-01-15"]
    after = cube_frame[cube_frame["date"] >= "2018-01-15"]
    frame = shapley_attribution(before, after, [], "revenue")
    assert frame.empty


def test_shapley_zero_change_does_not_divide_by_zero():
    before = _frame({"A": 10.0})
    after = _frame({"A": 10.0})
    frame = shapley_attribution(before, after, ["segment"], "value")
    assert frame["attributed_change"].iloc[0] == 0.0
    assert np.isnan(frame["share_of_change"].iloc[0])


def _frame(values: dict[str, float]):
    import pandas as pd

    return pd.DataFrame({"segment": list(values), "value": list(values.values())})
