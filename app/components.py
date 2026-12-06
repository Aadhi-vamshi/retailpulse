"""Shared UI primitives and formatting for the RetailPulse application."""

from __future__ import annotations

import plotly.graph_objects as go
import streamlit as st

TEAL = "#0F766E"
DARK_TEAL = "#0B3B36"
AMBER = "#B45309"
RED = "#B91C1C"
BLUE = "#1D4ED8"
SLATE = "#475569"
LIGHT = "#F4F6F8"

CSS = """
<style>
  .block-container { padding-top: 1.6rem; padding-bottom: 3rem; max-width: 1240px; }
  html, body, [class*="css"] {
      font-family: "Inter", "Segoe UI", "Helvetica Neue", Arial, sans-serif;
  }
  .rp-hero {
      background: linear-gradient(120deg, #0B3B36 0%, #0F766E 100%);
      border-radius: 14px;
      padding: 26px 30px;
      color: #FFFFFF;
      margin-bottom: 22px;
  }
  .rp-hero .eyebrow {
      text-transform: uppercase; letter-spacing: .14em;
      font-size: 11px; opacity: .78; margin-bottom: 6px;
  }
  .rp-hero h1 { font-size: 27px; margin: 0 0 6px 0; font-weight: 700; color: #FFFFFF; }
  .rp-hero p { margin: 0; opacity: .88; font-size: 14px; max-width: 780px; }
  .rp-kpi {
      background: #FFFFFF; border: 1px solid #E3E8EE; border-radius: 12px;
      padding: 16px 18px; height: 100%;
      box-shadow: 0 1px 2px rgba(15, 23, 42, .04);
  }
  .rp-kpi-label {
      font-size: 12px; text-transform: uppercase; letter-spacing: .08em;
      color: #64748B; font-weight: 600; margin-bottom: 8px;
  }
  .rp-kpi-value { font-size: 25px; font-weight: 700; color: #0F172A; line-height: 1.15; }
  .rp-kpi-sub { font-size: 12px; color: #64748B; margin-top: 7px; }
  .rp-kpi-sub.up { color: #047857; }
  .rp-kpi-sub.down { color: #B91C1C; }
  .rp-section { font-size: 19px; font-weight: 700; color: #0F172A; margin: 26px 0 4px 0; }
  .rp-caption { font-size: 13px; color: #64748B; margin-bottom: 12px; }
  .rp-callout {
      background: #F0FDFA; border-left: 4px solid #0F766E; border-radius: 8px;
      padding: 14px 18px; font-size: 14px; color: #134E4A; line-height: 1.55;
  }
  .rp-warning {
      background: #FFFBEB; border-left: 4px solid #B45309; border-radius: 8px;
      padding: 14px 18px; font-size: 14px; color: #78350F; line-height: 1.55;
  }
  .rp-badge {
      display: inline-block; padding: 3px 10px; border-radius: 999px;
      font-size: 11px; font-weight: 700; letter-spacing: .04em;
  }
  .rp-badge.sim { background: #FEF3C7; color: #92400E; }
  .rp-badge.real { background: #DCFCE7; color: #166534; }
  div[data-testid="stMetricValue"] { font-size: 22px; }
  .stTabs [data-baseweb="tab-list"] { gap: 6px; }
  .stTabs [data-baseweb="tab"] { padding: 8px 16px; }
</style>
"""


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def page_header(title: str, subtitle: str, eyebrow: str = "RetailPulse") -> None:
    st.markdown(
        f"""
        <div class="rp-hero">
          <div class="eyebrow">{eyebrow}</div>
          <h1>{title}</h1>
          <p>{subtitle}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def section(title: str, caption: str | None = None) -> None:
    st.markdown(f'<div class="rp-section">{title}</div>', unsafe_allow_html=True)
    if caption:
        st.markdown(f'<div class="rp-caption">{caption}</div>', unsafe_allow_html=True)


def callout(text: str) -> None:
    st.markdown(f'<div class="rp-callout">{text}</div>', unsafe_allow_html=True)


def warning(text: str) -> None:
    st.markdown(f'<div class="rp-warning">{text}</div>', unsafe_allow_html=True)


def simulated_badge() -> str:
    return '<span class="rp-badge sim">SIMULATED INCIDENT</span>'


def observed_badge() -> str:
    return '<span class="rp-badge real">OBSERVED DATA</span>'


def kpi_cards(items: list[dict[str, str]]) -> None:
    """Render KPI cards in a responsive grid.

    Six cards across a single row collapse into unreadable slivers on normal
    laptop widths, so more than four cards are split into rows of three.
    """
    if not items:
        return
    per_row = 4 if len(items) <= 4 else 3
    for start in range(0, len(items), per_row):
        row = items[start : start + per_row]
        columns = st.columns(len(row))
        for column, item in zip(columns, row, strict=True):
            sub_class = ""
            sub = item.get("sub", "")
            if sub.startswith("+"):
                sub_class = "up"
            elif sub.startswith("-"):
                sub_class = "down"
            with column:
                st.markdown(
                    f"""
                    <div class="rp-kpi">
                      <div class="rp-kpi-label" title="{item.get('help', '')}">{item['label']}</div>
                      <div class="rp-kpi-value">{item['value']}</div>
                      <div class="rp-kpi-sub {sub_class}">{sub}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )


def style_figure(figure: go.Figure, *, height: int = 360) -> go.Figure:
    figure.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=10, r=10, t=30, b=10),
        font=dict(family="Inter, Segoe UI, sans-serif", size=12, color="#334155"),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="left", x=0),
        hoverlabel=dict(bgcolor="white", font_size=12),
    )
    return figure


def fmt_brl(value: float | None) -> str:
    if value is None:
        return "n/a"
    magnitude = abs(value)
    if magnitude >= 1_000_000:
        return f"R$ {value / 1_000_000:,.2f}M"
    if magnitude >= 1_000:
        return f"R$ {value / 1_000:,.1f}K"
    return f"R$ {value:,.0f}"


def fmt_int(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:,.0f}"


def fmt_pct(value: float | None, digits: int = 1) -> str:
    if value is None:
        return "n/a"
    return f"{value:.{digits}%}"


def fmt_days(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.1f} days"


def fmt_score(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f} / 5"
