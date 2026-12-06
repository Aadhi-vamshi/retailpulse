"""Cube export and KPI artifact generation.

Separated from ingestion so the export can be re-run cheaply from an existing
DuckDB database without re-reading the raw CSVs.
"""

from __future__ import annotations

import logging
from pathlib import Path

import duckdb

from retailpulse import config

logger = logging.getLogger(__name__)


def export_parquet(con: duckdb.DuckDBPyConnection, query: str, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    con.execute(
        f"COPY ({query}) TO '{destination.as_posix()}' "
        f"(FORMAT PARQUET, COMPRESSION ZSTD)"
    )
    logger.info("Wrote %s (%.2f MB)", destination, destination.stat().st_size / 1_048_576)


def export_artifacts(con: duckdb.DuckDBPyConnection | None = None) -> dict[str, float]:
    """Export the cube, daily KPI table and customer-type split as Parquet."""
    owns_connection = con is None
    if con is None:
        con = duckdb.connect(str(config.DB_PATH), read_only=True)
    try:
        export_parquet(con, "SELECT * FROM cube ORDER BY date", config.CUBE_PATH)
        export_parquet(
            con, "SELECT * FROM daily_kpi ORDER BY date", config.DAILY_KPI_PATH
        )
    finally:
        if owns_connection:
            con.close()
    return {
        "cube_mb": round(config.CUBE_PATH.stat().st_size / 1_048_576, 2),
        "daily_kpi_mb": round(config.DAILY_KPI_PATH.stat().st_size / 1_048_576, 2),
    }


def load_cube(path: Path = config.CUBE_PATH):
    """Load the processed cube as a pandas DataFrame."""
    import pandas as pd

    if not path.exists():
        raise FileNotFoundError(
            f"Processed cube not found at {path}. Run `python -m retailpulse.pipeline` first."
        )
    return pd.read_parquet(path)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    print(export_artifacts())


if __name__ == "__main__":
    main()
