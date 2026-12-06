"""Executive Overview page."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import (
    AMBER,
    BLUE,
    SLATE,
    TEAL,
    callout,
    fmt_brl,
    fmt_days,
    fmt_int,
    fmt_pct,
    fmt_score,
    kpi_cards,
    page_header,
    section,
    style_figure,
)
from retailpulse.baseline import build_baseline, to_daily_series
from retailpulse.narrative import generate_narrative


def _window_metrics(daily: pd.DataFrame) -> dict[str, float | None]:
    revenue = float(daily["revenue"].sum())
    valid_orders = float(daily["valid_orders"].sum())
    orders = float(daily["orders"].sum())
    delivery_count = float(daily["delivery_count"].sum())
    review_count = float(daily["review_count"].sum())
    return {
        "revenue": revenue,
        "orders": orders,
        "aov": revenue / valid_orders if valid_orders else None,
        "cancellation_rate": float(daily["cancelled_orders"].sum()) / orders if orders else None,
        "delivery_days": (
            float(daily["delivery_days_sum"].sum()) / delivery_count if delivery_count else None
        ),
        "review_score": (
            float(daily["review_sum"].sum()) / review_count if review_count else None
        ),
    }


def _delta(current: float | None, previous: float | None, *, inverse: bool = False) -> str:
    if current is None or previous in (None, 0):
        return "vs previous period: n/a"
    change = (current - previous) / abs(previous)
    arrow = "+" if change >= 0 else ""
    good = change >= 0
    if inverse:
        good = change <= 0
    prefix = "improving" if good else "worsening"
    return f"{arrow}{change:.1%} vs previous period ({prefix})"


def render(cube: pd.DataFrame, daily: pd.DataFrame, anomalies: pd.DataFrame) -> None:
    page_header(
        "Executive Overview",
        "Revenue, orders and customer experience across the Olist marketplace, "
        "with a same-weekday baseline and statistically screened anomalies.",
        eyebrow="RetailPulse | Observed Data",
    )

    daily = daily.copy()
    daily["date"] = pd.to_datetime(daily["date"])
    min_date = daily["date"].min().date()
    max_date = daily["date"].max().date()
    default_start = max(min_date, (daily["date"].max() - pd.Timedelta(days=119)).date())
    selection = st.sidebar.date_input(
        "Analysis window",
        value=(default_start, max_date),
        min_value=min_date,
        max_value=max_date,
        help="Filters every metric and chart on this page.",
    )
    if isinstance(selection, tuple) and len(selection) == 2:
        start, end = selection
    else:
        start, end = default_start, max_date

    window = daily[(daily["date"] >= pd.Timestamp(start)) & (daily["date"] <= pd.Timestamp(end))]
    length = (pd.Timestamp(end) - pd.Timestamp(start)).days + 1
    previous_end = pd.Timestamp(start) - pd.Timedelta(days=1)
    previous_start = previous_end - pd.Timedelta(days=length - 1)
    previous = daily[
        (daily["date"] >= previous_start) & (daily["date"] <= previous_end)
    ]

    current_metrics = _window_metrics(window)
    previous_metrics = _window_metrics(previous)

    kpi_cards(
        [
            {
                "label": "Revenue",
                "value": fmt_brl(current_metrics["revenue"]),
                "sub": _delta(current_metrics["revenue"], previous_metrics["revenue"]),
                "help": "Merchandise value in BRL, excluding freight and cancelled orders.",
            },
            {
                "label": "Orders",
                "value": fmt_int(current_metrics["orders"]),
                "sub": _delta(current_metrics["orders"], previous_metrics["orders"]),
                "help": "All order statuses in the selected window.",
            },
            {
                "label": "Average Order Value",
                "value": fmt_brl(current_metrics["aov"]),
                "sub": _delta(current_metrics["aov"], previous_metrics["aov"]),
                "help": "Revenue divided by non-cancelled orders.",
            },
            {
                "label": "Cancellation Rate",
                "value": fmt_pct(current_metrics["cancellation_rate"]),
                "sub": _delta(
                    current_metrics["cancellation_rate"],
                    previous_metrics["cancellation_rate"],
                    inverse=True,
                ),
                "help": "Cancelled orders divided by all orders.",
            },
            {
                "label": "Delivery Time",
                "value": fmt_days(current_metrics["delivery_days"]),
                "sub": _delta(
                    current_metrics["delivery_days"],
                    previous_metrics["delivery_days"],
                    inverse=True,
                ),
                "help": "Average days from purchase to customer delivery.",
            },
            {
                "label": "Review Score",
                "value": fmt_score(current_metrics["review_score"]),
                "sub": _delta(current_metrics["review_score"], previous_metrics["review_score"]),
                "help": "Average of the latest review per order.",
            },
        ]
    )

    section("Revenue trend and expected baseline", "Same-weekday baseline with a 2-sigma band.")
    full_series = to_daily_series(daily, value_col="revenue", fill_value=0.0)
    baseline = build_baseline(full_series)
    baseline = baseline[
        (baseline["date"] >= pd.Timestamp(start)) & (baseline["date"] <= pd.Timestamp(end))
    ]
    figure = go.Figure()
    figure.add_trace(
        go.Scatter(
            x=baseline["date"],
            y=baseline["expected_upper"],
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=baseline["date"],
            y=baseline["expected_lower"],
            fill="tonexty",
            fillcolor="rgba(15, 118, 110, 0.12)",
            line=dict(width=0),
            name="Expected band",
            hoverinfo="skip",
        )
    )
    figure.add_trace(
        go.Scatter(
            x=baseline["date"],
            y=baseline["expected"],
            name="Expected (4-week same weekday)",
            line=dict(color=SLATE, width=1.6, dash="dash"),
        )
    )
    figure.add_trace(
        go.Scatter(
            x=baseline["date"],
            y=baseline["actual"],
            name="Actual revenue",
            line=dict(color=TEAL, width=2.4),
        )
    )
    figure.update_yaxes(title="Revenue (BRL)")
    st.plotly_chart(style_figure(figure), width="stretch")

    left, right = st.columns([1.35, 1])
    with left:
        section("Monthly revenue", "Seasonality and the November 2017 Black Friday spike.")
        monthly = (
            daily.assign(month=daily["date"].dt.to_period("M").dt.to_timestamp())
            .groupby("month", as_index=False)["revenue"]
            .sum()
        )
        monthly = monthly[
            (monthly["month"] >= pd.Timestamp(start).replace(day=1))
            & (monthly["month"] <= pd.Timestamp(end))
        ]
        bar = go.Figure(
            go.Bar(x=monthly["month"], y=monthly["revenue"], marker_color=TEAL, name="Revenue")
        )
        bar.update_yaxes(title="Revenue (BRL)")
        st.plotly_chart(style_figure(bar, height=320), width="stretch")

    with right:
        section("New vs returning revenue", "Customer type is assigned by first valid purchase date.")
        customer = cube.copy()
        customer["date"] = pd.to_datetime(customer["date"])
        customer = customer[
            (customer["date"] >= pd.Timestamp(start)) & (customer["date"] <= pd.Timestamp(end))
        ]
        pivot = (
            customer.groupby(["date", "customer_type"], observed=True)["revenue"]
            .sum()
            .unstack(fill_value=0)
        )
        area = go.Figure()
        colors = {"new": BLUE, "returning": AMBER}
        for column in pivot.columns:
            area.add_trace(
                go.Scatter(
                    x=pivot.index,
                    y=pivot[column],
                    name=str(column).title(),
                    stackgroup="one",
                    line=dict(width=0.6, color=colors.get(str(column), TEAL)),
                )
            )
        area.update_yaxes(title="Revenue (BRL)")
        st.plotly_chart(style_figure(area, height=320), width="stretch")

    section("Detected anomalies", "Robust z-score above 3 against the same-weekday baseline.")
    if anomalies.empty:
        callout("No anomalies exceeded the conservative threshold in this dataset.")
    else:
        filtered = anomalies.copy()
        filtered["date"] = pd.to_datetime(filtered["date"])
        filtered = filtered[
            (filtered["date"] >= pd.Timestamp(start)) & (filtered["date"] <= pd.Timestamp(end))
        ]
        if filtered.empty:
            callout("No anomalies were detected inside the selected window.")
        else:
            display = filtered[
                ["date", "kpi", "actual", "expected", "pct_deviation", "robust_z", "severity"]
            ].sort_values("date", ascending=False)
            st.dataframe(
                display,
                width="stretch",
                hide_index=True,
                column_config={
                    "date": st.column_config.DateColumn("Date", format="YYYY-MM-DD"),
                    "kpi": "KPI",
                    "actual": st.column_config.NumberColumn("Actual", format="%.2f"),
                    "expected": st.column_config.NumberColumn("Expected", format="%.2f"),
                    "pct_deviation": st.column_config.NumberColumn(
                        "Deviation", format="percent"
                    ),
                    "robust_z": st.column_config.NumberColumn("Robust z", format="%.2f"),
                    "severity": "Severity",
                },
            )

    section("Business summary", "Generated deterministically from the selected comparison.")
    current_top = (
        cube.assign(date=lambda frame: pd.to_datetime(frame["date"]))
        .loc[lambda frame: (frame["date"] >= pd.Timestamp(start)) & (frame["date"] <= pd.Timestamp(end))]
        .groupby("product_category", observed=True)["revenue"]
        .sum()
        .sort_values(ascending=False)
    )
    top_category = current_top.index[0] if not current_top.empty else "n/a"
    top_share = float(current_top.iloc[0] / current_top.sum()) if not current_top.empty else 0.0
    narrative = generate_narrative(
        kpi_label="Revenue",
        period_label=f"{start} to {end}",
        comparison_label=f"{previous_start.date()} to {previous_end.date()}",
        total_change=float(current_metrics["revenue"] - previous_metrics["revenue"]),
        total_change_pct=(
            (current_metrics["revenue"] - previous_metrics["revenue"])
            / previous_metrics["revenue"]
            if previous_metrics["revenue"]
            else None
        ),
        top_dimension="product category",
        top_segment=str(top_category),
        top_share=top_share if top_share else None,
        significant=None,
    )
    callout(narrative)
    st.caption(
        "Revenue is merchandise value in BRL. Simulated incidents are never mixed into "
        "observed results; see the Incident Benchmark page for those."
    )
