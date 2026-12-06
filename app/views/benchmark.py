"""Incident Benchmark page: controlled validation of the diagnostic engine."""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import (
    SLATE,
    TEAL,
    callout,
    fmt_int,
    fmt_pct,
    kpi_cards,
    page_header,
    section,
    simulated_badge,
    style_figure,
    warning,
)
from retailpulse import config


def _cause_text(ground_truth: dict) -> str:
    causes = ground_truth.get("causes", [])
    return "; ".join(
        f"{config.DIMENSIONS.get(cause['dimension'], cause['dimension'])} = {cause.get('segment')}"
        for cause in causes
    )


def _matches(candidate: dict, causes: list[dict]) -> bool:
    for cause in causes:
        if candidate["dimension"] != cause["dimension"]:
            continue
        segment = cause.get("segment")
        if segment is None or candidate["segment"] == segment:
            return True
    return False


def render(benchmark: dict) -> None:
    page_header(
        "Incident Benchmark",
        "Three controlled incidents are injected into the real Olist order fact and "
        "diagnosed with the same engine used on observed data. Ground truth is known.",
        eyebrow="Scientific Validation | Simulated Incidents",
    )
    st.markdown(simulated_badge(), unsafe_allow_html=True)
    st.caption(
        "These are synthetic perturbations of real orders, not observed business events. "
        "They exist to test whether the diagnostic engine recovers a known cause."
    )

    summary = benchmark["summary"]
    kpi_cards(
        [
            {
                "label": "Top-1 accuracy",
                "value": fmt_pct(summary["top1_accuracy"], 0),
                "sub": "ground truth ranked first",
                "help": "Share of incident/severity runs where the true cause was the top candidate.",
            },
            {
                "label": "Top-3 accuracy",
                "value": fmt_pct(summary["top3_accuracy"], 0),
                "sub": "ground truth in top three",
                "help": "Share of runs where the true cause appeared in the top three candidates.",
            },
            {
                "label": "Detection rate",
                "value": fmt_pct(summary["detection_rate"], 0),
                "sub": "significant and correctly signed",
                "help": "Share of runs with a statistically significant change in the injected direction.",
            },
            {
                "label": "False-positive rate",
                "value": fmt_pct(summary["false_positive_rate"], 0),
                "sub": f"{summary['flagged_controls']} of {summary['control_windows']} control windows",
                "help": "Share of non-incident control windows flagged by the same rule.",
            },
        ]
    )

    runs = benchmark["runs"]
    labels = {run["incident_id"]: run["label"] for run in runs}
    incident_id = st.selectbox(
        "Incident",
        options=list(labels),
        format_func=lambda key: labels[key],
    )
    severities = sorted({float(run["severity"]) for run in runs if run["incident_id"] == incident_id})
    severity = st.select_slider(
        "Injected severity",
        options=severities,
        value=max(severities),
        format_func=lambda value: f"{value:.0%}",
    )
    run = next(
        item
        for item in runs
        if item["incident_id"] == incident_id and abs(float(item["severity"]) - severity) < 1e-9
    )
    ground_truth = run["ground_truth"]
    diagnosis = run["diagnosis"]

    section("Ground truth", "Known before the engine runs; never used by the diagnostic code.")
    truth_columns = st.columns(4)
    truth_columns[0].metric("KPI", config.KPI_LABELS.get(ground_truth["kpi"], ground_truth["kpi"]))
    truth_columns[1].metric("Window", f"{ground_truth['window']['start']} to {ground_truth['window']['end']}")
    truth_columns[2].metric("Mechanism", ground_truth["mechanism"].replace("_", " ").title())
    truth_columns[3].metric("Affected orders", fmt_int(ground_truth.get("affected_orders")))
    st.markdown(f"**True cause:** {_cause_text(ground_truth)}")
    st.caption(ground_truth.get("description", ""))

    section("Engine result", "Ranked candidates from decomposition across all four dimensions.")
    status = st.columns(3)
    status[0].metric("Detected", "Yes" if run["detected"] else "No")
    status[1].metric("Top-1 correct", "Yes" if run["top1"] else "No")
    status[2].metric("Top-3 correct", "Yes" if run["top3"] else "No")
    if run["detected"] and run["top1"]:
        callout("The engine detected a significant change and ranked the true cause first.")
    elif run["detected"]:
        warning(
            "The change was detected, but the true cause was not ranked first. "
            "Inspect the ranking and the drill-down path."
        )
    else:
        warning(
            "The engine did not flag a significant change at this severity. "
            "This is reported honestly rather than tuned away."
        )

    causes = ground_truth.get("causes", [])
    candidates = pd.DataFrame(diagnosis["candidates"]).head(10)
    if not candidates.empty:
        candidates["dimension_label"] = candidates["dimension"].map(config.DIMENSIONS)
        candidates["match"] = candidates.apply(lambda row: _matches(row.to_dict(), causes), axis=1)
        display = candidates[
            ["dimension_label", "segment", "contribution", "match"]
        ].rename(
            columns={
                "dimension_label": "Dimension",
                "segment": "Segment",
                "contribution": "Contribution",
                "match": "Ground truth",
            }
        )
        st.dataframe(
            display,
            width="stretch",
            hide_index=True,
            column_config={
                "Contribution": st.column_config.NumberColumn(format="%.2f"),
                "Ground truth": st.column_config.CheckboxColumn(),
            },
        )
        chart = candidates.iloc[::-1]
        figure = go.Figure(
            go.Bar(
                x=chart["contribution"],
                y=chart["segment"].astype(str),
                orientation="h",
                marker_color=[
                    TEAL if matched else SLATE for matched in chart["match"]
                ],
                customdata=chart["dimension_label"],
                hovertemplate="%{y}<br>%{customdata}<br>%{x:,.2f}<extra></extra>",
            )
        )
        figure.update_xaxes(title="Contribution to change")
        st.plotly_chart(style_figure(figure, height=380), width="stretch")

    callout(diagnosis["narrative"])
    if diagnosis.get("drill_path"):
        st.caption(f"Diagnostic path: {diagnosis['drill_path']}")

    section("Severity sensitivity", "Accuracy as the injected magnitude changes.")
    by_severity = summary["by_severity"]
    severity_frame = pd.DataFrame(
        [
            {
                "Severity": key,
                "Top-1": value["top1_accuracy"],
                "Top-3": value["top3_accuracy"],
                "Detection": value["detection_rate"],
            }
            for key, value in by_severity.items()
        ]
    )
    figure = go.Figure()
    for column, color in (("Top-1", TEAL), ("Top-3", "#5EEAD4"), ("Detection", SLATE)):
        figure.add_trace(
            go.Bar(x=severity_frame["Severity"], y=severity_frame[column], name=column, marker_color=color)
        )
    figure.update_layout(barmode="group", yaxis_tickformat=".0%")
    figure.update_yaxes(title="Rate", range=[0, 1.05])
    st.plotly_chart(style_figure(figure, height=340), width="stretch")
    st.dataframe(severity_frame, width="stretch", hide_index=True)

    with st.expander("All incident runs and control windows"):
        run_table = pd.DataFrame(
            [
                {
                    "Incident": item["label"],
                    "Severity": f"{item['severity']:.0%}",
                    "Detected": item["detected"],
                    "Top-1": item["top1"],
                    "Top-3": item["top3"],
                    "Direction correct": item["direction_correct"],
                    "Change": item["diagnosis"]["pct_change"],
                }
                for item in runs
            ]
        )
        st.dataframe(
            run_table,
            width="stretch",
            hide_index=True,
            column_config={"Change": st.column_config.NumberColumn(format="percent")},
        )
        st.markdown("**Control windows (no incident injected)**")
        st.dataframe(
            pd.DataFrame(benchmark["controls"]),
            width="stretch",
            hide_index=True,
            column_config={
                "pct_change": st.column_config.NumberColumn("Change", format="percent")
            },
        )
    st.caption(
        f"Seed {benchmark['seed']} · generated {benchmark['generated_at']} · "
        "runs are reproducible with the same data and seed."
    )
