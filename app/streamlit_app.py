"""Streamlit entry point for RetailPulse."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "app"))

from components import inject_css  # noqa: E402
from retailpulse import config  # noqa: E402
from views import autopsy, benchmark, executive, methodology  # noqa: E402

st.set_page_config(
    page_title="RetailPulse | Business Intelligence & Metric Autopsy",
    page_icon="📊",
    layout="wide",
    initial_sidebar_state="expanded",
)


@st.cache_resource(show_spinner=False)
def load_data():
    missing = [
        path.name
        for path in (
            config.CUBE_PATH,
            config.DAILY_KPI_PATH,
            config.ANOMALY_PATH,
            config.INCIDENT_RESULTS_PATH,
        )
        if not path.exists()
    ]
    if missing:
        return None, missing
    cube = pd.read_parquet(config.CUBE_PATH)
    daily = pd.read_parquet(config.DAILY_KPI_PATH)
    anomalies = pd.read_parquet(config.ANOMALY_PATH)
    benchmark_payload = json.loads(config.INCIDENT_RESULTS_PATH.read_text(encoding="utf-8"))
    return (cube, daily, anomalies, benchmark_payload), []


def main() -> None:
    inject_css()
    data, missing = load_data()
    if data is None:
        st.error(
            "Processed artifacts are missing: "
            + ", ".join(missing)
            + ". Run `python -m retailpulse.pipeline` from the repository root, then reload."
        )
        st.stop()
    cube, daily, anomalies, benchmark_payload = data

    st.sidebar.markdown(
        """
        <div style="padding: 4px 0 14px 0;">
          <div style="font-size: 21px; font-weight: 800; color: #0F766E;">RetailPulse</div>
          <div style="font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: #64748B;">
            Business Intelligence &amp; Metric Autopsy
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    page_options = [
        "Executive Overview",
        "Metric Autopsy",
        "Incident Benchmark",
        "Methodology",
    ]
    requested = st.query_params.get("page", "")
    default_index = page_options.index(requested) if requested in page_options else 0
    page = st.sidebar.radio(
        "Navigation",
        page_options,
        index=default_index,
        label_visibility="collapsed",
    )
    st.sidebar.divider()
    st.sidebar.caption(
        f"Data window: {pd.to_datetime(daily['date']).min():%b %Y} to "
        f"{pd.to_datetime(daily['date']).max():%b %Y}"
    )
    st.sidebar.caption(f"Cube rows: {len(cube):,}")
    st.sidebar.caption("Source: Olist Brazilian E-Commerce (BRL)")
    st.sidebar.caption(
        "Incident results are simulated perturbations of real orders, clearly labelled."
    )

    if page == "Executive Overview":
        executive.render(cube, daily, anomalies)
    elif page == "Metric Autopsy":
        autopsy.render(cube)
    elif page == "Incident Benchmark":
        benchmark.render(benchmark_payload)
    else:
        methodology.render()

    st.sidebar.divider()
    st.sidebar.caption("RetailPulse v1.0 · Reproducible analytics portfolio project")


if __name__ == "__main__":
    main()
