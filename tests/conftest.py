"""Shared synthetic fixtures.

Tests never download or read the real Olist data. The fixtures below reproduce
the shapes and edge cases the analytical engine must handle.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


@pytest.fixture
def cube_frame() -> pd.DataFrame:
    """Two-period cube with four dimensions and clean additive bases."""
    rng = np.random.default_rng(7)
    rows = []
    for day in pd.date_range("2018-01-01", "2018-01-28", freq="D"):
        for state in ("SP", "RJ"):
            for category in ("cat_a", "cat_b"):
                for payment in ("credit_card", "boleto"):
                    orders = int(rng.integers(5, 20))
                    valid = orders - int(rng.integers(0, 3))
                    cancelled = orders - valid
                    revenue = float(valid * rng.uniform(80, 160))
                    rows.append(
                        {
                            "date": day,
                            "customer_state": state,
                            "product_category": category,
                            "payment_type": payment,
                            "customer_type": "new" if rng.random() < 0.4 else "returning",
                            "orders": orders,
                            "valid_orders": valid,
                            "cancelled_orders": cancelled,
                            "items": valid,
                            "revenue": revenue,
                            "freight": float(valid * 10),
                            "delivery_days_sum": float(valid * 8),
                            "delivery_count": valid,
                            "late_deliveries": int(valid * 0.1),
                            "review_sum": float(valid * 4),
                            "review_count": valid,
                        }
                    )
    frame = pd.DataFrame(rows)
    frame["average_order_value"] = frame["revenue"] / frame["valid_orders"]
    frame["cancellation_rate"] = frame["cancelled_orders"] / frame["orders"]
    frame["avg_delivery_days"] = frame["delivery_days_sum"] / frame["delivery_count"]
    frame["avg_review_score"] = frame["review_sum"] / frame["review_count"]
    return frame


@pytest.fixture
def ratio_frames() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Before/after frames where mix and rate both move."""
    before = pd.DataFrame(
        {
            "segment": ["A", "B", "C"],
            "numerator": [100.0, 200.0, 300.0],
            "denominator": [100.0, 200.0, 300.0],
        }
    )
    after = pd.DataFrame(
        {
            "segment": ["A", "B", "C"],
            "numerator": [90.0, 260.0, 240.0],
            "denominator": [60.0, 240.0, 300.0],
        }
    )
    return before, after


@pytest.fixture
def order_fact_frame() -> pd.DataFrame:
    """Minimal order-level fact with every column the incident engine needs."""
    dates = pd.date_range("2018-01-01", "2018-03-31", freq="D")
    rng = np.random.default_rng(11)
    rows = []
    for index, day in enumerate(dates):
        for sequence in range(6):
            order_id = f"o{index}-{sequence}"
            state = "SP" if sequence % 2 == 0 else "RJ"
            payment = "credit_card" if sequence % 3 else "boleto"
            category = "bed_bath_table" if sequence % 2 else "health_beauty"
            valid = 0 if sequence == 5 and index % 17 == 0 else 1
            revenue = float(rng.uniform(40, 200)) if valid else 0.0
            rows.append(
                {
                    "order_id": order_id,
                    "purchase_date": day,
                    "purchase_month": day.replace(day=1),
                    "customer_state": state,
                    "product_category": category,
                    "payment_type": payment,
                    "customer_type": "new" if sequence % 2 else "returning",
                    "items": 1 if valid else 0,
                    "revenue": revenue,
                    "freight": 10.0 if valid else 0.0,
                    "order_status": "delivered" if valid else "canceled",
                    "valid_order": valid,
                    "cancelled": 1 - valid,
                    "primary_seller_id": f"s{sequence % 3}",
                    "seller_state": "SP",
                    "delivery_days": 8.0 if valid else np.nan,
                    "late_delivery": 0,
                    "review_score": 4.0 if valid else np.nan,
                    "orders": 1,
                    "delivery_days_sum": 8.0 if valid else 0.0,
                    "delivery_count": valid,
                    "review_sum": 4.0 if valid else 0.0,
                    "review_count": valid,
                }
            )
    return pd.DataFrame(rows)


@pytest.fixture
def incident_fact_frame() -> pd.DataFrame:
    """Order fact spanning every injected incident window.

    The fixture mirrors the real ``order_fact`` shape so the incident injectors
    and the diagnostic engine can be exercised end to end without the raw data.
    """
    dates = pd.date_range("2018-01-01", "2018-07-31", freq="D")
    rows = []
    for index, day in enumerate(dates):
        for sequence in range(20):
            order_id = f"o{index:03d}-{sequence:02d}"
            state = "SP" if sequence % 2 == 0 else "RJ"
            payment = "credit_card" if sequence % 3 else "boleto"
            category = "bed_bath_table" if sequence % 2 == 0 else "health_beauty"
            seller = f"s{sequence % 5}"
            seller_state = "SP" if sequence % 5 != 4 else "RJ"
            revenue = float(50 + (sequence * 7) % 150)
            rows.append(
                {
                    "order_id": order_id,
                    "purchase_date": day,
                    "purchase_month": day.replace(day=1),
                    "customer_state": state,
                    "product_category": category,
                    "payment_type": payment,
                    "customer_type": "new" if sequence % 2 else "returning",
                    "items": 1,
                    "revenue": revenue,
                    "freight": 10.0,
                    "order_status": "delivered",
                    "valid_order": 1,
                    "cancelled": 0,
                    "primary_seller_id": seller,
                    "seller_state": seller_state,
                    "delivery_days": float(5 + sequence % 10),
                    "late_delivery": 0,
                    "review_score": 4.0,
                    "orders": 1,
                    "delivery_days_sum": float(5 + sequence % 10),
                    "delivery_count": 1,
                    "review_sum": 4.0,
                    "review_count": 1,
                }
            )
    return pd.DataFrame(rows)
