"""Generate architecture diagrams, the KPI tree and the executive PDF.

The script reads only the committed processed artifacts, so it can be re-run
without the 120 MB raw Olist CSVs. Run with::

    python docs/build_docs.py
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.patches as patches
import matplotlib.pyplot as plt
import pandas as pd
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

ROOT = Path(__file__).resolve().parents[1]
PROCESSED = ROOT / "data" / "processed"
DOCS = ROOT / "docs"
DOCS.mkdir(parents=True, exist_ok=True)

TEAL = "#0F766E"
SLATE = "#334155"
AMBER = "#B45309"
RED = "#B91C1C"
BLUE = "#1D4ED8"
LIGHT = "#F1F5F9"
BORDER = "#CBD5E1"


# ---------------------------------------------------------------------------
# Diagrams
# ---------------------------------------------------------------------------
def _box(ax, x, y, width, height, title, body, color):
    rect = patches.FancyBboxPatch(
        (x, y),
        width,
        height,
        boxstyle="round,pad=0.012,rounding_size=0.018",
        linewidth=1.1,
        edgecolor=color,
        facecolor="white",
    )
    ax.add_patch(rect)
    ax.add_patch(
        patches.FancyBboxPatch(
            (x, y + height - 0.075),
            width,
            0.075,
            boxstyle="round,pad=0.012,rounding_size=0.018",
            linewidth=0,
            facecolor=color,
            alpha=0.12,
        )
    )
    ax.text(x + 0.018, y + height - 0.038, title, fontsize=9.5, weight="bold", color=color, va="center")
    ax.text(
        x + 0.018,
        y + height - 0.105,
        body,
        fontsize=7.4,
        color=SLATE,
        va="top",
        linespacing=1.35,
    )


def _arrow(ax, start, end, color=SLATE):
    ax.annotate(
        "",
        xy=end,
        xytext=start,
        arrowprops={"arrowstyle": "-|>", "color": color, "lw": 1.2, "shrinkA": 2, "shrinkB": 2},
    )


def build_architecture() -> Path:
    fig, ax = plt.subplots(figsize=(13, 6.4))
    ax.set_xlim(0, 13)
    ax.set_ylim(0, 6.4)
    ax.axis("off")

    ax.text(0.2, 6.15, "RetailPulse architecture", fontsize=16, weight="bold", color=SLATE)
    ax.text(
        0.2,
        5.85,
        "Reproducible DuckDB + SQL pipeline feeding a diagnostic engine and a four-page Streamlit application.",
        fontsize=9,
        color="#475569",
    )

    _box(
        ax, 0.2, 3.9, 2.3, 1.55,
        "1. Source",
        "Olist Brazilian e-commerce\n9 CSV files, ~120 MB\n99,441 orders\nReal data, not synthetic",
        BLUE,
    )
    _box(
        ax, 2.8, 3.9, 2.4, 1.55,
        "2. Staging (DuckDB)",
        "01_staging.sql\nTyped columns, deduplication,\nreferential integrity views\nraw_* -> stg_*",
        TEAL,
    )
    _box(
        ax, 5.5, 3.9, 2.5, 1.55,
        "3. Order fact + cube",
        "02_daily_segment_cube.sql\nOne primary category / payment /\nseller per order (no fan-out)\nadditive bases + ratio KPIs",
        TEAL,
    )
    _box(
        ax, 8.3, 3.9, 2.3, 1.55,
        "4. KPI tree",
        "03_kpi_tree.sql\nRevenue = Orders x Items/Order\nx Avg Item Price\nAOV, cancellation, delivery, reviews",
        TEAL,
    )
    _box(
        ax, 10.9, 3.9, 1.9, 1.55,
        "5. Artifacts",
        "cube.parquet\n(< 1 MB)\ndaily_kpi.parquet\nanomalies.parquet",
        AMBER,
    )

    for start, end in (
        ((2.5, 4.67), (2.8, 4.67)),
        ((5.2, 4.67), (5.5, 4.67)),
        ((8.0, 4.67), (8.3, 4.67)),
        ((10.6, 4.67), (10.9, 4.67)),
    ):
        _arrow(ax, start, end)

    _box(
        ax, 0.2, 1.85, 3.0, 1.6,
        "Baseline + anomalies",
        "Previous four same weekdays\nSTL trend / weekly seasonality\nrobust z = residual / (1.4826 x MAD)\nthreshold |z| > 3",
        BLUE,
    )
    _box(
        ax, 3.5, 1.85, 3.2, 1.6,
        "Root-cause engine",
        "Additive + mix/rate decomposition\nExact 16-subset Shapley (24 perms)\nGreedy drill-down\nSimpson's paradox + significance",
        TEAL,
    )
    _box(
        ax, 7.0, 1.85, 2.7, 1.6,
        "Controlled benchmark",
        "3 incidents x 3 severities\nseed = 42, independent injection\ntop-1 / top-3 / detection\ncontrol windows",
        AMBER,
    )
    _box(
        ax, 10.0, 1.85, 2.8, 1.6,
        "Streamlit application",
        "Executive overview\nMetric autopsy\nIncident benchmark\nMethodology + limitations",
        BLUE,
    )

    _arrow(ax, (5.0, 3.9), (1.7, 3.45))
    _arrow(ax, (6.75, 3.9), (5.1, 3.45))
    _arrow(ax, (9.45, 3.9), (8.35, 3.45))
    _arrow(ax, (6.75, 3.9), (11.4, 3.45))
    _arrow(ax, (3.2, 2.65), (3.5, 2.65))
    _arrow(ax, (6.7, 2.65), (7.0, 2.65))
    _arrow(ax, (9.7, 2.65), (10.0, 2.65))

    ax.text(
        0.2,
        1.25,
        "Deterministic narrative layer",
        fontsize=10,
        weight="bold",
        color=SLATE,
    )
    ax.text(
        0.2,
        0.95,
        "Every sentence is assembled from computed values. No language model, no invented causes, "
        "no observed data mixed with simulated incidents.",
        fontsize=8.4,
        color="#475569",
    )
    ax.text(
        0.2,
        0.55,
        "Verification: revenue reconciles exactly from order fact to cube; order count is preserved; "
        "tests run on synthetic fixtures so CI never needs raw data.",
        fontsize=8.4,
        color="#475569",
    )

    path = DOCS / "architecture.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


def build_kpi_tree() -> Path:
    fig, ax = plt.subplots(figsize=(12, 6.2))
    ax.set_xlim(0, 12)
    ax.set_ylim(0, 6.2)
    ax.axis("off")

    ax.text(0.2, 5.95, "KPI tree and decomposition paths", fontsize=16, weight="bold", color=SLATE)
    ax.text(
        0.2,
        5.65,
        "Additive KPIs reconcile exactly. Ratio KPIs split into a mix effect and a rate effect.",
        fontsize=9,
        color="#475569",
    )

    root = patches.FancyBboxPatch(
        (4.6, 4.55), 2.8, 0.75,
        boxstyle="round,pad=0.02,rounding_size=0.02",
        facecolor=TEAL, edgecolor=TEAL,
    )
    ax.add_patch(root)
    ax.text(6.0, 4.93, "Revenue (BRL)", fontsize=11, weight="bold", color="white", ha="center", va="center")
    ax.text(6.0, 4.72, "SUM(order_items.price), freight excluded", fontsize=7, color="white", ha="center", va="center")

    children = [
        (0.6, "Orders", "COUNT(DISTINCT order_id)\nall statuses"),
        (4.4, "Items per Order", "Items / Valid Orders\ncancelled contribute 0"),
        (8.2, "Average Item Price", "Revenue / Items\nmerchandise only"),
    ]
    for x, title, body in children:
        rect = patches.FancyBboxPatch(
            (x, 3.15), 3.2, 0.85,
            boxstyle="round,pad=0.02,rounding_size=0.02",
            facecolor="white", edgecolor=TEAL, linewidth=1.2,
        )
        ax.add_patch(rect)
        ax.text(x + 0.15, 3.78, title, fontsize=10, weight="bold", color=TEAL)
        ax.text(x + 0.15, 3.55, body, fontsize=7.4, color=SLATE, va="top")
        ax.plot([6.0, x + 1.6], [4.55, 4.0], color=BORDER, lw=1.2)
        _arrow(ax, (x + 1.6, 4.05), (x + 1.6, 4.0))

    secondary = [
        (0.6, "Average Order Value", "Revenue / Valid Orders\nmix vs rate decomposition"),
        (3.3, "Cancellation Rate", "Cancelled / Orders\ntwo-proportion z-test"),
        (6.0, "Delivery Duration", "Days / Delivered\nlate-delivery rate"),
        (8.7, "Review Score", "Sum / Reviews\nlatest review per order"),
    ]
    for x, title, body in secondary:
        rect = patches.FancyBboxPatch(
            (x, 1.35), 2.55, 1.05,
            boxstyle="round,pad=0.02,rounding_size=0.02",
            facecolor=LIGHT, edgecolor=BORDER, linewidth=1.0,
        )
        ax.add_patch(rect)
        ax.text(x + 0.13, 2.18, title, fontsize=9, weight="bold", color=SLATE)
        ax.text(x + 0.13, 1.92, body, fontsize=7.2, color=SLATE, va="top")

    ax.text(
        0.2,
        0.55,
        "Diagnostic layer: segment ranking -> additive / mix-rate decomposition -> Shapley attribution -> "
        "drill-down -> Simpson check -> significance -> deterministic narrative.",
        fontsize=8.4,
        color="#475569",
    )

    path = DOCS / "kpi_tree.png"
    fig.savefig(path, dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return path


# ---------------------------------------------------------------------------
# Executive PDF
# ---------------------------------------------------------------------------
def _styles():
    styles = getSampleStyleSheet()
    styles.add(
        ParagraphStyle(
            "TitleBig",
            parent=styles["Title"],
            fontName="Helvetica-Bold",
            fontSize=26,
            leading=30,
            textColor=colors.HexColor(SLATE),
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            "SubTitle",
            parent=styles["Normal"],
            fontName="Helvetica",
            fontSize=11,
            leading=15,
            textColor=colors.HexColor("#475569"),
            spaceAfter=14,
        )
    )
    styles.add(
        ParagraphStyle(
            "H1x",
            parent=styles["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=15,
            leading=18,
            textColor=colors.HexColor(TEAL),
            spaceBefore=10,
            spaceAfter=6,
        )
    )
    styles.add(
        ParagraphStyle(
            "H2x",
            parent=styles["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=11.5,
            leading=14,
            textColor=colors.HexColor(SLATE),
            spaceBefore=8,
            spaceAfter=4,
        )
    )
    styles.add(
        ParagraphStyle(
            "Bodyx",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9.4,
            leading=13.2,
            textColor=colors.HexColor("#1F2937"),
            alignment=TA_LEFT,
            spaceAfter=5,
        )
    )
    styles.add(
        ParagraphStyle(
            "Bulletx",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=9.2,
            leading=12.6,
            textColor=colors.HexColor("#1F2937"),
            leftIndent=12,
            bulletIndent=2,
            spaceAfter=3,
        )
    )
    styles.add(
        ParagraphStyle(
            "Smallx",
            parent=styles["BodyText"],
            fontName="Helvetica",
            fontSize=8,
            leading=11,
            textColor=colors.HexColor("#64748B"),
        )
    )
    return styles


def _table(data, col_widths=None, header=True):
    table = Table(data, colWidths=col_widths, hAlign="LEFT")
    style = [
        ("FONTNAME", (0, 0), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.6),
        ("TEXTCOLOR", (0, 0), (-1, -1), colors.HexColor("#1F2937")),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor(BORDER)),
    ]
    if header:
        style += [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(TEAL)),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ]
        style.append(("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]))
    table.setStyle(TableStyle(style))
    return table


def build_pdf() -> Path:
    daily = pd.read_parquet(PROCESSED / "daily_kpi.parquet")
    anomalies = pd.read_parquet(PROCESSED / "anomalies.parquet")
    quality = json.loads((PROCESSED / "data_quality.json").read_text(encoding="utf-8"))
    benchmark = json.loads((PROCESSED / "incident_results.json").read_text(encoding="utf-8"))

    revenue = float(daily["revenue"].sum())
    orders = float(daily["orders"].sum())
    valid = float(daily["valid_orders"].sum())
    cancelled = float(daily["cancelled_orders"].sum())
    items = float(daily["items"].sum())
    delivery_days = float(daily["delivery_days_sum"].sum())
    delivery_count = float(daily["delivery_count"].sum())
    review_sum = float(daily["review_sum"].sum())
    review_count = float(daily["review_count"].sum())
    aov = revenue / valid if valid else 0.0
    cancel_rate = cancelled / orders if orders else 0.0
    avg_delivery = delivery_days / delivery_count if delivery_count else 0.0
    avg_review = review_sum / review_count if review_count else 0.0
    items_per_order = items / valid if valid else 0.0
    avg_item_price = revenue / items if items else 0.0

    window_start = pd.to_datetime(daily["date"]).min().strftime("%d %b %Y")
    window_end = pd.to_datetime(daily["date"]).max().strftime("%d %b %Y")
    summary = benchmark["summary"]
    quality_checks = quality["quality"]["checks_passed"]
    recon = quality["quality"]["revenue_reconciliation"]

    styles = _styles()
    path = DOCS / "executive_summary.pdf"
    doc = SimpleDocTemplate(
        str(path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title="RetailPulse Executive Summary",
        author="RetailPulse Analytics",
    )
    story = []

    story.append(Spacer(1, 18 * mm))
    story.append(Paragraph("RetailPulse", styles["TitleBig"]))
    story.append(
        Paragraph(
            "Enterprise Retail Intelligence &amp; KPI Root-Cause Analytics",
            styles["H2x"],
        )
    )
    story.append(
        Paragraph(
            f"Executive summary | Observed window {window_start} to {window_end} | "
            "Olist Brazilian e-commerce (BRL)",
            styles["SubTitle"],
        )
    )
    story.append(
        Paragraph(
            "This document separates two things that are often blurred together: "
            "<b>observed results</b> computed from the real Olist dataset, and "
            "<b>simulated incidents</b> injected into that data to test the diagnostic engine. "
            "No simulated result is presented as an observed business event.",
            styles["Bodyx"],
        )
    )
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("1. Headline observed metrics", styles["H1x"]))
    story.append(
        _table(
            [
                ["Metric", "Value", "Definition"],
                ["Revenue", f"BRL {revenue:,.0f}", "Merchandise value, freight excluded, cancelled orders contribute 0"],
                ["Orders", f"{orders:,.0f}", "All order statuses inside the analysis window"],
                ["Valid orders", f"{valid:,.0f}", "Orders not cancelled or unavailable"],
                ["Average order value", f"BRL {aov:,.2f}", "Revenue / valid orders"],
                ["Items", f"{items:,.0f}", "Order item rows on valid orders"],
                ["Items per order", f"{items_per_order:,.2f}", "Items / valid orders"],
                ["Average item price", f"BRL {avg_item_price:,.2f}", "Revenue / items"],
                ["Cancellation rate", f"{cancel_rate:.2%}", "Cancelled orders / all orders"],
                ["Average delivery", f"{avg_delivery:,.2f} days", "Purchase to customer delivery"],
                ["Average review", f"{avg_review:,.2f} / 5", "Latest review per order"],
            ],
            col_widths=[42 * mm, 38 * mm, 94 * mm],
        )
    )
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("2. Anomaly screening", styles["H1x"]))
    severity = anomalies["severity"].value_counts().to_dict() if not anomalies.empty else {}
    story.append(
        Paragraph(
            f"The same-weekday baseline with a robust z-score (threshold |z| &gt; 3) flagged "
            f"<b>{len(anomalies):,} KPI-days</b> across the observed window. "
            f"Critical: {severity.get('critical', 0)}; high: {severity.get('high', 0)}; "
            f"medium: {severity.get('medium', 0)}. The threshold is deliberately conservative, "
            "so ordinary noise is not escalated as an incident.",
            styles["Bodyx"],
        )
    )
    story.append(Spacer(1, 3 * mm))

    story.append(Paragraph("3. Root-cause engine", styles["H1x"]))
    for text in (
        "<b>Additive decomposition</b> splits the change by segment and reconciles exactly to the total.",
        "<b>Mix/rate decomposition</b> separates composition effects from within-segment rate effects for ratio KPIs.",
        "<b>Exact Shapley</b> evaluates all 16 dimension subsets through 24 permutations and allocates the signed change.",
        "<b>Greedy drill-down</b> builds an interpretable path until a segment explains at least 60% of the movement.",
        "<b>Simpson's paradox</b> checks whether the aggregate direction conflicts with the weighted majority of segments.",
        "<b>Significance</b> uses two-proportion z-tests, bootstrap intervals, permutation tests and Benjamini-Hochberg control.",
        "<b>Deterministic narrative</b> assembles sentences from computed values only; no language model is used.",
    ):
        story.append(Paragraph(text, styles["Bulletx"], bulletText="•"))

    story.append(PageBreak())

    story.append(Paragraph("4. Controlled incident benchmark", styles["H1x"]))
    story.append(
        Paragraph(
            "Three incidents are injected independently into the real order fact with seed 42: a "
            "credit-card payment outage in Sao Paulo, a low-price bed_bath_table mix shift, and a "
            "logistics failure for SP sellers. Each is run at 10%, 20% and 40% severity. "
            "The engine never sees the ground truth.",
            styles["Bodyx"],
        )
    )
    story.append(
        _table(
            [
                ["Severity", "Top-1 accuracy", "Top-3 accuracy", "Detection rate"],
                ["10%", f"{summary['by_severity']['10%']['top1_accuracy']:.0%}", f"{summary['by_severity']['10%']['top3_accuracy']:.0%}", f"{summary['by_severity']['10%']['detection_rate']:.0%}"],
                ["20%", f"{summary['by_severity']['20%']['top1_accuracy']:.0%}", f"{summary['by_severity']['20%']['top3_accuracy']:.0%}", f"{summary['by_severity']['20%']['detection_rate']:.0%}"],
                ["40%", f"{summary['by_severity']['40%']['top1_accuracy']:.0%}", f"{summary['by_severity']['40%']['top3_accuracy']:.0%}", f"{summary['by_severity']['40%']['detection_rate']:.0%}"],
                ["Overall", f"{summary['top1_accuracy']:.0%}", f"{summary['top3_accuracy']:.0%}", f"{summary['detection_rate']:.0%}"],
            ],
            col_widths=[30 * mm, 44 * mm, 44 * mm, 44 * mm],
        )
    )
    story.append(Spacer(1, 3 * mm))
    story.append(
        Paragraph(
            f"Precision is {summary['precision']:.0%}; the false-positive rate is "
            f"{summary['false_positive_rate']:.0%} across {summary['control_windows']} control windows. "
            "Detection is limited by the seven-day incident windows: a 10% change is often inside the "
            "bootstrap interval even when the point estimate has the right sign. This is a statistical "
            "power limitation, not a hidden result.",
            styles["Bodyx"],
        )
    )

    story.append(Paragraph("5. Data quality and reconciliation", styles["H1x"]))
    story.append(
        _table(
            [
                ["Check", "Result"],
                ["Required nulls", "Passed" if quality_checks["no_required_nulls"] else "Failed"],
                ["Orphan foreign keys", "Passed" if quality_checks["no_orphan_foreign_keys"] else "Failed"],
                ["Duplicate staging keys", "Passed" if quality_checks["no_duplicate_keys"] else "Failed"],
                ["Revenue preserved order fact -> cube", f"Difference BRL {recon['difference']:.6f}"],
                ["Order count preserved", f"{recon['order_fact_rows']:,} -> {recon['cube_order_sum']:,}"],
            ],
            col_widths=[92 * mm, 82 * mm],
        )
    )
    story.append(Spacer(1, 4 * mm))

    story.append(Paragraph("6. Honest limitations", styles["H1x"]))
    for text in (
        "The benchmark is a controlled simulation. It measures the engine, not real business incidents.",
        "Seven-day windows give limited statistical power, especially at 10% severity.",
        "Each order is assigned one primary category, payment type and seller so the cube stays additive; this is a modelling choice, not a data fact.",
        "Raw CSVs are never committed. Reproduce them from the public Olist mirror and run the pipeline.",
        "Docker and Streamlit Community Cloud deployment depend on external services; verification status is reported separately in the README.",
    ):
        story.append(Paragraph(text, styles["Bulletx"], bulletText="•"))

    story.append(Spacer(1, 4 * mm))
    story.append(
        Paragraph(
            "Reproduce: <font name='Courier'>pip install -r requirements-dev.txt</font>, then "
            "<font name='Courier'>python -m retailpulse.pipeline</font> and "
            "<font name='Courier'>streamlit run app/streamlit_app.py</font>.",
            styles["Smallx"],
        )
    )

    def _footer(canvas, document):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(colors.HexColor("#64748B"))
        canvas.drawString(18 * mm, 9 * mm, "RetailPulse | Executive summary")
        canvas.drawRightString(
            A4[0] - 18 * mm, 9 * mm, f"Page {document.page}"
        )
        canvas.restoreState()

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    return path


def main() -> None:
    paths = [build_architecture(), build_kpi_tree(), build_pdf()]
    for path in paths:
        print(f"Wrote {path.relative_to(ROOT)} ({path.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
