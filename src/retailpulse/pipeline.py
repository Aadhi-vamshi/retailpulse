"""Pipeline orchestration: ingest -> model -> export -> anomalies -> benchmark.

Run with::

    python -m retailpulse.pipeline
"""

from __future__ import annotations

import json
import logging
import time

import pandas as pd

from retailpulse import config
from retailpulse.anomaly import detect_anomalies
from retailpulse.baseline import build_baseline, to_daily_series
from retailpulse.cube import export_artifacts
from retailpulse.evaluation import write_benchmark
from retailpulse.incidents import write_ground_truth
from retailpulse.ingest import build_database, connect

logger = logging.getLogger(__name__)

ANOMALY_KPIS = {
    "revenue": 0.0,
    "orders": 0.0,
    "cancellation_rate": None,
    "average_order_value": None,
}


def build_anomalies() -> pd.DataFrame:
    daily = pd.read_parquet(config.DAILY_KPI_PATH)
    daily["date"] = pd.to_datetime(daily["date"])
    frames = []
    for kpi, fill_value in ANOMALY_KPIS.items():
        series = to_daily_series(
            daily.rename(columns={kpi: "value"}),
            value_col="value",
            fill_value=fill_value,
        )
        baseline = build_baseline(series)
        flagged = detect_anomalies(baseline, kpi)
        if not flagged.empty:
            frames.append(flagged)
    anomalies = (
        pd.concat(frames, ignore_index=True)
        if frames
        else pd.DataFrame(
            columns=[
                "kpi",
                "date",
                "actual",
                "expected",
                "abs_deviation",
                "pct_deviation",
                "robust_z",
                "severity",
                "direction",
                "explanation",
            ]
        )
    )
    anomalies.to_parquet(config.ANOMALY_PATH, index=False)
    return anomalies


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    started = time.time()

    logger.info("Stage 1/5: ingestion, SQL modelling and data quality")
    report = build_database()
    print(json.dumps(report["quality"]["checks_passed"], indent=2))

    logger.info("Stage 2/5: exporting Parquet artifacts")
    con = connect(read_only=True)
    try:
        sizes = export_artifacts(con)
    finally:
        con.close()
    print(f"Artifacts: {sizes}")

    logger.info("Stage 3/5: baseline and anomaly detection")
    anomalies = build_anomalies()
    print(f"Anomalies flagged: {len(anomalies)}")

    logger.info("Stage 4/5: incident ground truth")
    print(write_ground_truth())

    logger.info("Stage 5/5: incident benchmark")
    benchmark = write_benchmark()
    print(json.dumps(benchmark["summary"], indent=2))

    print(f"Pipeline finished in {time.time() - started:.1f}s")


if __name__ == "__main__":
    main()
