"""Controlled incident injection with exact, reproducible ground truth.

Three simulated incidents are applied independently to the real Olist order
fact table (never cumulatively), each with a fixed seed of 42:

1. Payment outage  - remove a share of credit-card orders in Sao Paulo (SP).
2. Product mix     - promote low-price orders in one category, unit price intact.
3. Logistics shock - cancellations and late deliveries for SP sellers in SP.

Severity variants (10%, 20%, 40%) reuse the same random stream so the variants
are nested and reproducible.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from retailpulse import config

SEED = 42


@dataclass(frozen=True)
class IncidentSpec:
    incident_id: str
    label: str
    kpi: str
    start: str
    end: str
    mechanism: str
    description: str
    severities: tuple[float, ...] = (0.10, 0.20, 0.40)


INCIDENTS: tuple[IncidentSpec, ...] = (
    IncidentSpec(
        incident_id="payment_outage",
        label="Credit-card payment outage in Sao Paulo",
        kpi="revenue",
        start="2018-02-01",
        end="2018-02-07",
        mechanism="demand_removal",
        description=(
            "40% of credit-card orders shipped to SP are removed for seven days, "
            "simulating a payment-provider outage."
        ),
    ),
    IncidentSpec(
        incident_id="product_mix_shift",
        label="Low-price promotion in bed_bath_table",
        kpi="average_order_value",
        start="2018-07-01",
        end="2018-07-10",
        mechanism="mix_shift",
        description=(
            "Low-price bed_bath_table orders are duplicated for ten days, increasing "
            "the category's share of orders while unit prices stay unchanged. This is "
            "a mix experiment, not a price change."
        ),
    ),
    IncidentSpec(
        incident_id="logistics_failure",
        label="Logistics failure for SP sellers",
        kpi="cancellation_rate",
        start="2018-06-01",
        end="2018-06-05",
        mechanism="service_failure",
        description=(
            "SP sellers shipping to SP see more cancellations and late deliveries "
            "for five days."
        ),
    ),
)


def load_order_fact(con) -> pd.DataFrame:
    frame = con.execute("SELECT * FROM order_fact").df()
    frame["purchase_date"] = pd.to_datetime(frame["purchase_date"])
    # Order-level equivalents of the cube's additive bases.
    frame["orders"] = 1
    frame["delivery_days_sum"] = frame["delivery_days"].fillna(0.0)
    frame["delivery_count"] = frame["delivery_days"].notna().astype(int)
    frame["review_sum"] = frame["review_score"].fillna(0.0)
    frame["review_count"] = frame["review_score"].notna().astype(int)
    return frame


def _window(frame: pd.DataFrame, start: str, end: str) -> pd.DataFrame:
    mask = (frame["purchase_date"] >= pd.Timestamp(start)) & (
        frame["purchase_date"] <= pd.Timestamp(end)
    )
    return frame.loc[mask]


def inject_payment_outage(
    frame: pd.DataFrame, severity: float, *, seed: int = SEED
) -> tuple[pd.DataFrame, dict[str, object]]:
    spec = INCIDENTS[0]
    rng = np.random.default_rng(seed)
    window = _window(frame, spec.start, spec.end)
    target = window[
        (window["customer_state"] == "SP") & (window["payment_type"] == "credit_card")
    ]
    order_ids = target["order_id"].to_numpy()
    remove_count = int(round(severity * len(order_ids)))
    removed = rng.choice(order_ids, size=remove_count, replace=False) if remove_count else []
    simulated = frame[~frame["order_id"].isin(removed)].copy()
    ground_truth = {
        "incident_id": spec.incident_id,
        "label": spec.label,
        "severity": severity,
        "kpi": spec.kpi,
        "window": {"start": spec.start, "end": spec.end},
        "mechanism": spec.mechanism,
        "causes": [
            {"dimension": "payment_type", "segment": "credit_card"},
            {"dimension": "customer_state", "segment": "SP"},
        ],
        "expected_direction": "decline",
        "affected_orders": int(remove_count),
        "description": spec.description,
    }
    return simulated, ground_truth


def inject_mix_shift(
    frame: pd.DataFrame, severity: float, *, seed: int = SEED
) -> tuple[pd.DataFrame, dict[str, object]]:
    spec = INCIDENTS[1]
    rng = np.random.default_rng(seed)
    window = _window(frame, spec.start, spec.end)
    category = window[
        (window["product_category"] == "bed_bath_table") & (window["items"] > 0)
    ].copy()
    if category.empty:
        return frame.copy(), _mix_ground_truth(spec, severity, 0, float("nan"))
    category["unit_price"] = category["revenue"] / category["items"]
    threshold = float(category["unit_price"].median())
    low_price = category[category["unit_price"] <= threshold]
    add_count = int(round(severity * len(category)))
    if add_count == 0 or low_price.empty:
        return frame.copy(), _mix_ground_truth(spec, severity, 0, threshold)
    low_sample = rng.choice(
        low_price["order_id"].to_numpy(), size=add_count, replace=True
    )
    duplicates = low_price.set_index("order_id").loc[low_sample].reset_index()
    duplicates["order_id"] = [
        f"{order_id}-MIX{index}" for index, order_id in enumerate(duplicates["order_id"])
    ]
    simulated = pd.concat([frame, duplicates], ignore_index=True)
    return simulated, _mix_ground_truth(
        spec, severity, add_count, threshold, category="bed_bath_table"
    )


def _mix_ground_truth(
    spec: IncidentSpec,
    severity: float,
    affected: int,
    threshold: float,
    *,
    category: str = "bed_bath_table",
) -> dict[str, object]:
    return {
        "incident_id": spec.incident_id,
        "label": spec.label,
        "severity": severity,
        "kpi": spec.kpi,
        "window": {"start": spec.start, "end": spec.end},
        "mechanism": spec.mechanism,
        "causes": [{"dimension": "product_category", "segment": category}],
        "expected_direction": "decline",
        "affected_orders": int(affected),
        "low_price_threshold_brl": None if not np.isfinite(threshold) else round(threshold, 2),
        "description": spec.description,
    }


def inject_logistics_failure(
    frame: pd.DataFrame, severity: float, *, seed: int = SEED
) -> tuple[pd.DataFrame, dict[str, object]]:
    spec = INCIDENTS[2]
    rng = np.random.default_rng(seed)
    window = _window(frame, spec.start, spec.end)
    sellers = (
        frame.groupby("primary_seller_id", observed=True)["order_id"]
        .count()
        .sort_values(ascending=False)
        .head(10)
        .index
    )
    target = window[
        (window["customer_state"] == "SP")
        & (window["seller_state"] == "SP")
        & (window["primary_seller_id"].isin(sellers))
    ]
    order_ids = target["order_id"].to_numpy()
    cancel_count = int(round(severity * len(order_ids)))
    late_count = int(round(severity * len(order_ids)))
    cancelled = rng.choice(order_ids, size=cancel_count, replace=False) if cancel_count else []
    remaining = np.setdiff1d(order_ids, cancelled)
    late = rng.choice(remaining, size=min(late_count, len(remaining)), replace=False)

    simulated = frame.copy()
    cancel_mask = simulated["order_id"].isin(cancelled)
    simulated.loc[cancel_mask, "cancelled"] = 1
    simulated.loc[cancel_mask, "valid_order"] = 0
    simulated.loc[cancel_mask, "order_status"] = "canceled"
    simulated.loc[cancel_mask, "revenue"] = 0.0
    simulated.loc[cancel_mask, "items"] = 0

    late_mask = simulated["order_id"].isin(late) & simulated["delivery_days"].notna()
    simulated.loc[late_mask, "delivery_days"] = (
        simulated.loc[late_mask, "delivery_days"] + 3
    )
    simulated.loc[late_mask, "late_delivery"] = 1

    ground_truth = {
        "incident_id": spec.incident_id,
        "label": spec.label,
        "severity": severity,
        "kpi": spec.kpi,
        "window": {"start": spec.start, "end": spec.end},
        "mechanism": spec.mechanism,
        "causes": [
            {"dimension": "customer_state", "segment": "SP"},
        ],
        "expected_direction": "increase",
        "affected_orders": int(len(order_ids)),
        "cancelled_orders": int(cancel_count),
        "late_orders": int(len(late)),
        "seller_group": "top_10_sellers_shipping_to_SP",
        "description": spec.description,
    }
    return simulated, ground_truth


def build_ground_truth() -> dict[str, object]:
    """Static incident definitions saved for auditability."""
    return {
        "seed": SEED,
        "note": (
            "Simulated incidents injected into the real Olist order fact. They are "
            "clearly labelled simulations, not observed business events."
        ),
        "incidents": [
            {
                "incident_id": spec.incident_id,
                "label": spec.label,
                "kpi": spec.kpi,
                "window": {"start": spec.start, "end": spec.end},
                "mechanism": spec.mechanism,
                "severities": list(spec.severities),
                "description": spec.description,
            }
            for spec in INCIDENTS
        ],
    }


def write_ground_truth(path: Path = config.GROUND_TRUTH_PATH) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_ground_truth(), indent=2), encoding="utf-8")
    return path
