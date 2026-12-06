"""Central configuration: paths, analysis window, dimensions and KPI metadata.

All paths are derived from the repository root so the project is portable across
local machines, CI runners and containers. Nothing here contains secrets.
"""

from __future__ import annotations

from pathlib import Path
from typing import Final

PROJECT_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
DATA_DIR: Final[Path] = PROJECT_ROOT / "data"
RAW_DIR: Final[Path] = DATA_DIR / "raw"
PROCESSED_DIR: Final[Path] = DATA_DIR / "processed"
INCIDENT_DIR: Final[Path] = DATA_DIR / "incidents"
SQL_DIR: Final[Path] = PROJECT_ROOT / "sql"
DOCS_DIR: Final[Path] = PROJECT_ROOT / "docs"

DB_PATH: Final[Path] = PROCESSED_DIR / "retailpulse.duckdb"
CUBE_PATH: Final[Path] = PROCESSED_DIR / "cube.parquet"
DAILY_KPI_PATH: Final[Path] = PROCESSED_DIR / "daily_kpi.parquet"
ANOMALY_PATH: Final[Path] = PROCESSED_DIR / "anomalies.parquet"
GROUND_TRUTH_PATH: Final[Path] = INCIDENT_DIR / "ground_truth.json"
INCIDENT_RESULTS_PATH: Final[Path] = PROCESSED_DIR / "incident_results.json"
QUALITY_REPORT_PATH: Final[Path] = PROCESSED_DIR / "data_quality.json"

# Stable analysis period requested for the project.
ANALYSIS_START: Final[str] = "2017-01-01"
ANALYSIS_END: Final[str] = "2018-08-31"

# Dimensions used by decomposition, Shapley and drill-down.
DIMENSIONS: Final[dict[str, str]] = {
    "customer_state": "Customer State",
    "product_category": "Product Category",
    "payment_type": "Payment Type",
    "customer_type": "Customer Type",
}
CUBE_DIMENSIONS: Final[list[str]] = list(DIMENSIONS)

# Additive base columns available in the cube (safe to SUM across rows).
ADDITIVE_COLUMNS: Final[list[str]] = [
    "orders",
    "valid_orders",
    "cancelled_orders",
    "items",
    "revenue",
    "freight",
    "delivery_days_sum",
    "delivery_count",
    "late_deliveries",
    "review_sum",
    "review_count",
]

# Ratio KPIs expressed as numerator / denominator over additive columns.
RATIO_KPIS: Final[dict[str, tuple[str, str]]] = {
    "average_order_value": ("revenue", "valid_orders"),
    "cancellation_rate": ("cancelled_orders", "orders"),
    "avg_delivery_days": ("delivery_days_sum", "delivery_count"),
    "avg_review_score": ("review_sum", "review_count"),
}

KPI_LABELS: Final[dict[str, str]] = {
    "revenue": "Revenue (BRL)",
    "orders": "Orders",
    "items": "Items",
    "average_order_value": "Average Order Value (BRL)",
    "cancellation_rate": "Cancellation Rate",
    "avg_delivery_days": "Average Delivery Days",
    "avg_review_score": "Average Review Score",
    "items_per_order": "Items per Order",
    "avg_item_price": "Average Item Price (BRL)",
}

# KPI tree documentation used by the methodology page and README.
KPI_DEFINITIONS: Final[list[dict[str, str]]] = [
    {
        "kpi": "Revenue",
        "formula": "Valid Orders x Items per Valid Order x Average Item Price",
        "numerator": "SUM(order_items.price)",
        "denominator": "n/a",
        "grain": "Order (non-cancelled, non-unavailable)",
        "inclusion": "Merchandise value in BRL; freight excluded; cancelled orders contribute 0.",
    },
    {
        "kpi": "Orders",
        "formula": "COUNT(DISTINCT order_id)",
        "numerator": "order_id",
        "denominator": "n/a",
        "grain": "Order",
        "inclusion": "All order statuses within the analysis window.",
    },
    {
        "kpi": "Average Order Value",
        "formula": "Revenue / Valid Orders",
        "numerator": "Revenue",
        "denominator": "Orders with status not in (canceled, unavailable)",
        "grain": "Order",
        "inclusion": "Ratio KPI; denominator excludes cancelled orders.",
    },
    {
        "kpi": "Items per Order",
        "formula": "Items / Valid Orders",
        "numerator": "SUM(order_items rows)",
        "denominator": "Valid Orders",
        "grain": "Order line",
        "inclusion": "Cancelled orders contribute zero items.",
    },
    {
        "kpi": "Average Item Price",
        "formula": "Revenue / Items",
        "numerator": "Revenue",
        "denominator": "Items",
        "grain": "Order line",
        "inclusion": "Merchandise price only.",
    },
    {
        "kpi": "Cancellation Rate",
        "formula": "Cancelled Orders / Orders",
        "numerator": "Orders with status = canceled",
        "denominator": "All orders",
        "grain": "Order",
        "inclusion": "Unavailable orders are not counted as cancellations.",
    },
    {
        "kpi": "Average Delivery Duration",
        "formula": "SUM(delivery days) / Delivered Orders",
        "numerator": "Days from purchase to customer delivery",
        "denominator": "Orders with a delivery timestamp",
        "grain": "Order",
        "inclusion": "Only delivered orders; negative durations are retained for QA review.",
    },
    {
        "kpi": "Average Review Score",
        "formula": "SUM(review score) / Reviews",
        "numerator": "1-5 review score",
        "denominator": "Orders with a review",
        "grain": "Order (latest review)",
        "inclusion": "Latest review per order is used to avoid duplication.",
    },
    {
        "kpi": "New vs Returning Contribution",
        "formula": "Revenue split by first-purchase flag",
        "numerator": "Revenue",
        "denominator": "n/a",
        "grain": "Customer unique id",
        "inclusion": (
            "New = valid order on the customer's first valid purchase date; "
            "invalid orders are not applicable."
        ),
    },
]
