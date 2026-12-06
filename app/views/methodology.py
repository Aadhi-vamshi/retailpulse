"""Methodology page: data model, formulas, assumptions and limitations."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from components import callout, page_header, section
from retailpulse import config


def render() -> None:
    page_header(
        "Methodology",
        "How RetailPulse turns raw marketplace transactions into reproducible, "
        "statistically screened root-cause analysis.",
        eyebrow="Documentation",
    )

    section("Data model", "One order, one primary category, one primary payment type, one seller.")
    st.markdown(
        """
- **Source:** Olist Brazilian E-Commerce Public Dataset (Kaggle `olistbr/brazilian-ecommerce`),
  loaded from a public CSV mirror. Analysis window: **January 2017 to August 2018**.
- **Currency:** Brazilian Real (BRL). No silent currency conversion.
- **Grain:** `order_fact` has exactly one row per order. Each order receives one
  **primary category**, **primary payment type** and **primary seller** (largest
  revenue contribution, deterministic tie-break). This prevents the classic
  item/payment join fan-out from inflating revenue.
- **Cube grain:** Date x Customer State x Product Category x Payment Type x Customer Type.
- **Revenue:** merchandise value from order items, excluding freight. Cancelled and
  unavailable orders contribute zero revenue; they remain in the all-status order count,
  while revenue per order uses valid orders only.
"""
    )

    section("KPI definitions", "Every KPI is computed from additive bases, never from averaged averages.")
    kpi_frame = pd.DataFrame(config.KPI_DEFINITIONS)
    st.dataframe(
        kpi_frame.rename(
            columns={
                "kpi": "KPI",
                "formula": "Formula",
                "numerator": "Numerator",
                "denominator": "Denominator",
                "grain": "Grain",
                "inclusion": "Inclusion rules",
            }
        ),
        width="stretch",
        hide_index=True,
    )

    section("Baseline and anomaly detection")
    st.markdown(
        """
- **Expected value:** mean of the same weekday over the previous four weeks.
  At least three historical observations are required.
- **Robust z-score:** residual divided by `1.4826 x MAD`. A fixed threshold of
  `|z| > 3` flags an anomaly.
- **STL decomposition:** weekly seasonality and trend are estimated with a robust
  STL fit for diagnostics. Missing days are interpolated only for the decomposition,
  never for reported metrics.
- **Known limitation:** the marketplace grew strongly over 2017-2018 and the
  November 2017 Black Friday spike is a genuine structural event. A four-week
  baseline lags persistent growth, so some trend-driven flags are expected.
"""
    )

    section("Decomposition and attribution")
    st.latex(r"\Delta_{s} = v_{s,1} - v_{s,0}, \qquad \sum_s \Delta_s = \Delta_{\text{total}}")
    st.latex(
        r"\text{Mix} = \sum_s (w_{s,1} - w_{s,0})\, r_{s,0}, \qquad "
        r"\text{Rate} = \sum_s w_{s,1}\,(r_{s,1} - r_{s,0})"
    )
    st.latex(r"\text{Mix} + \text{Rate} = R_1 - R_0")
    st.markdown(
        """
- **Shapley attribution:** four players (state, category, payment, customer type),
  all 16 subsets evaluated through all 24 permutations. The characteristic function
  is the total absolute segment change captured by a coalition. Raw Shapley values
  satisfy efficiency; they are then used to allocate the signed total change so the
  attribution reconciles exactly.
- **Drill-down:** greedy selection of the dimension/segment explaining the largest
  share in the direction of the movement, stopping at 60% explained or depth three.
- **Simpson's paradox:** flagged only when the aggregate ratio moves opposite to the
  weighted majority of segments with at least 2% baseline weight and at least three
  comparable segments.
"""
    )

    section("Statistical validation")
    st.markdown(
        """
- **Rates:** two-sided two-proportion z-test with an unpooled 95% confidence interval.
- **Averages:** percentile bootstrap over daily observations (1,500 resamples, seed 42).
- **Permutation testing:** implemented for order-level mean comparisons.
- **Multiple testing:** Benjamini-Hochberg FDR control is available for segment scans.
- Findings below the 95% threshold are labelled unsupported rather than presented as causes.
"""
    )

    section("Incident simulation", "Ground truth is generated before diagnosis and never fed to the engine.")
    st.markdown(
        """
| Incident | Mechanism | Window | Injected effect |
|---|---|---|---|
| Payment outage | Demand removal | 2018-02-01 to 2018-02-07 | Remove 10/20/40% of SP credit-card orders |
| Product mix shift | Mix, not rate | 2018-07-01 to 2018-07-10 | Duplicate real low-price `bed_bath_table` orders, unit price unchanged |
| Logistics failure | Service failure | 2018-06-01 to 2018-06-05 | More cancellations and late deliveries for SP sellers shipping to SP |

All simulations use `numpy.random.default_rng(42)` and are applied independently
to the real order fact, never cumulatively.
"""
    )

    section("Assumptions and limitations")
    st.markdown(
        """
- **Primary-dimension assignment** keeps the cube additive; it intentionally ignores
  secondary categories/payment methods within a multi-item order.
- **Previous-window comparisons** can be affected by promotions, holidays and the
  strong growth trend. The executive page additionally shows a same-weekday baseline.
- **Delivery duration** includes extreme and negative timestamps present in the source;
  they are retained for transparency and flagged in data quality.
- **Reviews** are deduplicated to the latest review per order.
- **Customer type** is defined by the first valid purchase date of `customer_unique_id`.
- **Simulated incidents** validate the method; they are not evidence about Olist's
  real operations and are clearly separated throughout the app.
"""
    )
    callout(
        "Every number shown in the application is produced by the committed pipeline. "
        "No result is hardcoded, and no simulated incident is presented as observed data."
    )
