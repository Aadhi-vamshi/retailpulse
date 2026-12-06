"""Metric Autopsy page: decompose, attribute and explain a KPI movement."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import (
    AMBER,
    RED,
    SLATE,
    TEAL,
    callout,
    fmt_brl,
    fmt_int,
    fmt_pct,
    kpi_cards,
    page_header,
    section,
    style_figure,
    warning,
)
from retailpulse import config
from retailpulse.autopsy import run_autopsy

KPI_OPTIONS = {
    "Revenue (BRL)": "revenue",
    "Orders": "orders",
    "Average Order Value (BRL)": "average_order_value",
    "Cancellation Rate": "cancellation_rate",
    "Average Delivery Days": "avg_delivery_days",
    "Average Review Score": "avg_review_score",
}


def _format_kpi(kpi: str, value: float | None) -> str:
    if value is None:
        return "n/a"
    if kpi in {"revenue", "average_order_value", "avg_item_price"}:
        return fmt_brl(value)
    if kpi in {"cancellation_rate"}:
        return fmt_pct(value)
    if kpi in {"avg_delivery_days"}:
        return f"{value:.1f} days"
    if kpi in {"avg_review_score"}:
        return f"{value:.2f} / 5"
    return fmt_int(value)


def render(cube: pd.DataFrame) -> None:
    page_header(
        "Metric Autopsy",
        "Select a KPI and two windows. RetailPulse decomposes the change, attributes it "
        "across four dimensions and tests whether the result is statistically supported.",
        eyebrow="Diagnostic Workbench | Observed Data",
    )

    cube = cube.copy()
    cube["date"] = pd.to_datetime(cube["date"])
    max_date = cube["date"].max().date()
    min_date = cube["date"].min().date()

    controls = st.columns([1.2, 1, 1, 1.6])
    with controls[0]:
        kpi_label = st.selectbox("KPI", list(KPI_OPTIONS), index=0)
    kpi = KPI_OPTIONS[kpi_label]
    default_after_end = max_date
    default_after_start = max(min_date, (pd.Timestamp(max_date) - pd.Timedelta(days=27)).date())
    default_before_end = default_after_start - pd.Timedelta(days=1)
    default_before_start = max(
        min_date, (pd.Timestamp(default_before_end) - pd.Timedelta(days=27)).date()
    )
    with controls[1]:
        after_start = st.date_input(
            "After start", value=default_after_start, min_value=min_date, max_value=max_date
        )
        after_end = st.date_input(
            "After end", value=default_after_end, min_value=min_date, max_value=max_date
        )
    with controls[2]:
        before_start = st.date_input(
            "Before start", value=default_before_start, min_value=min_date, max_value=max_date
        )
        before_end = st.date_input(
            "Before end", value=default_before_end, min_value=min_date, max_value=max_date
        )
    with controls[3]:
        dimensions = st.multiselect(
            "Segment dimensions",
            options=list(config.DIMENSIONS),
            default=list(config.DIMENSIONS),
            format_func=lambda key: config.DIMENSIONS[key],
        )

    if not dimensions:
        warning("Select at least one segment dimension to run the autopsy.")
        return
    if after_start > after_end or before_start > before_end:
        warning("Each window must have a start date on or before its end date.")
        return

    try:
        result = run_autopsy(
            cube,
            kpi,
            (str(after_start), str(after_end)),
            (str(before_start), str(before_end)),
            dimensions,
        )
    except ValueError as error:
        warning(str(error))
        return

    change = float(result["change"])
    kpi_cards(
        [
            {
                "label": "Before",
                "value": _format_kpi(kpi, float(result["total_before"])),
                "sub": result["before_label"],
                "help": "Baseline window, rescaled when window lengths differ.",
            },
            {
                "label": "After",
                "value": _format_kpi(kpi, float(result["total_after"])),
                "sub": result["after_label"],
                "help": "Analysis window.",
            },
            {
                "label": "Change",
                "value": _format_kpi(kpi, change),
                "sub": f"{result['pct_change']:+.1%}" if result["pct_change"] is not None else "n/a",
                "help": "Absolute and percentage change between windows.",
            },
            {
                "label": "Statistical support",
                "value": "Yes" if result["significance"].get("significant") else "No",
                "sub": str(result["significance"].get("test", "")),
                "help": "Bootstrap CI for averages; two-proportion z-test for rates.",
            },
        ]
    )

    callout(result["narrative"])

    if result["waterfall"]:
        section("Waterfall decomposition", "Segment contributions reconcile exactly to the total change.")
        steps = result["waterfall"]
        measures = ["absolute"] + ["relative"] * (len(steps) - 2) + ["total"]
        figure = go.Figure(
            go.Waterfall(
                x=[step["label"] for step in steps],
                y=[step["value"] for step in steps],
                measure=measures,
                connector=dict(line=dict(color="#CBD5E1")),
                increasing=dict(marker_color=TEAL),
                decreasing=dict(marker_color=RED),
                totals=dict(marker_color=SLATE),
                text=[f"{step['value']:,.0f}" for step in steps],
                textposition="outside",
            )
        )
        figure.update_yaxes(title=config.KPI_LABELS.get(kpi, kpi))
        st.plotly_chart(style_figure(figure, height=420), width="stretch")

    if result["mix_rate"]:
        section("Mix versus rate", "Mix effect plus rate effect equals the total ratio change.")
        mix_frame = pd.DataFrame(result["mix_rate"])
        mix_frame["dimension_label"] = mix_frame["dimension"].map(config.DIMENSIONS)
        figure = go.Figure()
        figure.add_trace(
            go.Bar(
                x=mix_frame["dimension_label"],
                y=mix_frame["mix_effect"],
                name="Mix effect",
                marker_color=AMBER,
            )
        )
        figure.add_trace(
            go.Bar(
                x=mix_frame["dimension_label"],
                y=mix_frame["rate_effect"],
                name="Rate effect",
                marker_color=TEAL,
            )
        )
        figure.update_layout(barmode="group")
        figure.update_yaxes(title="Effect on ratio")
        st.plotly_chart(style_figure(figure, height=330), width="stretch")
        st.dataframe(
            mix_frame[
                ["dimension_label", "mix_effect", "rate_effect", "total_change"]
            ].rename(
                columns={
                    "dimension_label": "Dimension",
                    "mix_effect": "Mix effect",
                    "rate_effect": "Rate effect",
                    "total_change": "Total change",
                }
            ),
            width="stretch",
            hide_index=True,
        )

    section("Segment contribution ranking", "Top segments across every selected dimension.")
    candidates = pd.DataFrame(result["candidates"]).head(15)
    if not candidates.empty:
        candidates["dimension_label"] = candidates["dimension"].map(config.DIMENSIONS)
        chart = candidates.head(12).iloc[::-1]
        figure = go.Figure(
            go.Bar(
                x=chart["contribution"],
                y=chart["segment"].astype(str),
                orientation="h",
                marker_color=[TEAL if value >= 0 else RED for value in chart["contribution"]],
                customdata=chart["dimension_label"],
                hovertemplate="%{y}<br>%{customdata}<br>Contribution: %{x:,.2f}<extra></extra>",
            )
        )
        figure.update_xaxes(title="Contribution to change")
        st.plotly_chart(style_figure(figure, height=420), width="stretch")
        display = candidates[
            ["dimension_label", "segment", "contribution", "before", "after"]
        ].rename(
            columns={
                "dimension_label": "Dimension",
                "segment": "Segment",
                "contribution": "Contribution",
                "before": "Before",
                "after": "After",
            }
        )
        st.dataframe(display, width="stretch", hide_index=True)

    if result["shapley"]:
        section("Shapley attribution", "Exact values over all 16 dimension subsets, allocated to the signed change.")
        shapley = pd.DataFrame(result["shapley"])
        shapley["dimension_label"] = shapley["dimension"].map(config.DIMENSIONS)
        figure = go.Figure(
            go.Bar(
                x=shapley["dimension_label"],
                y=shapley["attributed_change"],
                marker_color=TEAL,
                text=[f"{value:,.0f}" for value in shapley["attributed_change"]],
                textposition="outside",
            )
        )
        figure.update_yaxes(title="Attributed change")
        st.plotly_chart(style_figure(figure, height=330), width="stretch")
        st.dataframe(
            shapley[["dimension_label", "raw_shapley", "attributed_change", "share_of_change"]]
            .rename(
                columns={
                    "dimension_label": "Dimension",
                    "raw_shapley": "Raw Shapley",
                    "attributed_change": "Attributed change",
                    "share_of_change": "Share of change",
                }
            ),
            width="stretch",
            hide_index=True,
            column_config={
                "Share of change": st.column_config.NumberColumn(format="percent"),
                "Raw Shapley": st.column_config.NumberColumn(format="%.2f"),
                "Attributed change": st.column_config.NumberColumn(format="%.2f"),
            },
        )

    section("Diagnostic drill-down", "Greedy path until a segment explains at least 60% or depth 3.")
    if result["drilldown"]["path"]:
        callout(result["drill_path"])
        st.dataframe(
            pd.DataFrame(result["drilldown"]["path"])[
                ["depth", "dimension", "segment", "segment_share", "cumulative_share"]
            ].rename(
                columns={
                    "depth": "Depth",
                    "dimension": "Dimension",
                    "segment": "Segment",
                    "segment_share": "Segment share",
                    "cumulative_share": "Cumulative share",
                }
            ),
            width="stretch",
            hide_index=True,
            column_config={
                "Segment share": st.column_config.NumberColumn(format="percent"),
                "Cumulative share": st.column_config.NumberColumn(format="percent"),
            },
        )
    else:
        st.info("Drill-down is available for additive KPIs such as revenue and orders.")

    section("Statistical validation and paradox checks")
    significance = result["significance"]
    columns = st.columns(3)
    with columns[0]:
        st.metric(
            "p-value",
            f"{significance['p_value']:.4f}" if significance.get("p_value") is not None else "n/a",
        )
    with columns[1]:
        low = significance.get("ci_low")
        high = significance.get("ci_high")
        st.metric(
            "95% CI",
            f"{low:,.4f} to {high:,.4f}" if low is not None and high is not None else "n/a",
        )
    with columns[2]:
        st.metric(
            "Sample-size warning",
            "Yes" if significance.get("sample_size_warning") else "No",
        )
    if significance.get("sample_size_warning"):
        warning(
            "One window has fewer than 14 daily observations. Treat the confidence "
            "interval as indicative rather than definitive."
        )

    if result["simpson"]:
        for flag in result["simpson"]:
            warning(
                f"Simpson's paradox in {config.DIMENSIONS.get(flag['dimension'], flag['dimension'])}: "
                f"{flag['warning']}"
            )
    else:
        st.caption(
            "No Simpson's paradox was detected in the selected ratio dimensions."
            if kpi not in {"revenue", "orders"}
            else "Simpson's paradox checks apply to ratio KPIs."
        )
