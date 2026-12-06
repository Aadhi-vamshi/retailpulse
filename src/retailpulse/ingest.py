"""Reproducible Olist ingestion: schema validation, loading and data quality.

The raw CSVs are loaded into DuckDB as ``raw_*`` tables, transformed by the SQL
layer in ``sql/`` and exported as compact Parquet artifacts. Raw data and the
DuckDB working file are intentionally excluded from version control.
"""

from __future__ import annotations

import csv
import json
import logging
from pathlib import Path
from typing import Any

import duckdb

from retailpulse import config
from retailpulse.schema import EXPECTED_COLUMNS, REQUIRED_NOT_NULL, SOURCE_FILES

logger = logging.getLogger(__name__)

RAW_TABLE_PREFIX = "raw_"


class SourceValidationError(RuntimeError):
    """Raised when a source file is missing or structurally invalid."""


def _read_header(path: Path) -> list[str]:
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        return [column.strip().strip('"') for column in next(reader)]


def validate_sources(raw_dir: Path = config.RAW_DIR) -> dict[str, Any]:
    """Check that every expected CSV exists and exposes the expected columns."""
    report: dict[str, Any] = {"files": {}, "ok": True, "errors": []}
    for entity, filename in SOURCE_FILES.items():
        path = raw_dir / filename
        if not path.exists():
            message = f"Missing source file: {path}"
            report["errors"].append(message)
            report["ok"] = False
            continue
        header = _read_header(path)
        expected = EXPECTED_COLUMNS[entity]
        missing = [column for column in expected if column not in header]
        unexpected = [column for column in header if column not in expected]
        if missing:
            report["ok"] = False
            report["errors"].append(f"{filename}: missing columns {missing}")
        report["files"][entity] = {
            "file": filename,
            "columns": len(header),
            "missing_columns": missing,
            "unexpected_columns": unexpected,
            "size_bytes": path.stat().st_size,
        }
    if not report["ok"]:
        raise SourceValidationError("; ".join(report["errors"]))
    return report


def connect(
    db_path: Path = config.DB_PATH, *, read_only: bool = False
) -> duckdb.DuckDBPyConnection:
    """Open the project DuckDB database, creating parent folders if needed."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(db_path), read_only=read_only)


def load_raw(con: duckdb.DuckDBPyConnection, raw_dir: Path = config.RAW_DIR) -> dict[str, int]:
    """Load each CSV into a ``raw_<entity>`` table and return row counts."""
    counts: dict[str, int] = {}
    for entity, filename in SOURCE_FILES.items():
        path = (raw_dir / filename).as_posix()
        table = f"{RAW_TABLE_PREFIX}{entity}"
        con.execute(
            f"CREATE OR REPLACE TABLE {table} AS "
            f"SELECT * FROM read_csv_auto('{path}', header=true, sample_size=200000)"
        )
        counts[entity] = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        logger.info("Loaded %s rows into %s", counts[entity], table)
    return counts


def run_sql_file(con: duckdb.DuckDBPyConnection, path: Path) -> None:
    """Execute a multi-statement SQL file."""
    sql = path.read_text(encoding="utf-8")
    con.execute(sql)
    logger.info("Executed %s", path.name)


def _duplicate_count(con: duckdb.DuckDBPyConnection, table: str, key: list[str]) -> int:
    keys = ", ".join(key)
    query = (
        f"SELECT COALESCE(SUM(cnt - 1), 0) FROM "
        f"(SELECT COUNT(*) AS cnt FROM {table} GROUP BY {keys} HAVING COUNT(*) > 1)"
    )
    return int(con.execute(query).fetchone()[0])


def _null_counts(con: duckdb.DuckDBPyConnection, table: str, columns: list[str]) -> dict[str, int]:
    result: dict[str, int] = {}
    for column in columns:
        result[column] = int(
            con.execute(f"SELECT COUNT(*) FROM {table} WHERE {column} IS NULL").fetchone()[0]
        )
    return result


def quality_checks(con: duckdb.DuckDBPyConnection, counts: dict[str, int]) -> dict[str, Any]:
    """Run structural and referential data-quality checks against staging."""
    raw_keys = {
        "customers": ["customer_id"],
        "orders": ["order_id"],
        "order_items": ["order_id", "order_item_id"],
        "order_payments": ["order_id", "payment_sequential"],
        "order_reviews": ["review_id", "order_id"],
        "products": ["product_id"],
        "sellers": ["seller_id"],
    }
    duplicates = {
        entity: _duplicate_count(con, f"{RAW_TABLE_PREFIX}{entity}", key)
        for entity, key in raw_keys.items()
    }
    # Staging table names differ from the raw entity names for payments and
    # reviews (stg_payments / stg_reviews), so they are mapped explicitly.
    staging_keys = {
        "customers": ["customer_id"],
        "orders": ["order_id"],
        "order_items": ["order_id", "order_item_id"],
        "payments": ["order_id", "payment_sequential"],
        "reviews": ["review_id", "order_id"],
        "products": ["product_id"],
        "sellers": ["seller_id"],
    }
    staging_duplicates = {
        entity: _duplicate_count(con, f"stg_{entity}", key)
        for entity, key in staging_keys.items()
    }
    reused_review_ids = int(
        con.execute(
            "SELECT COUNT(1) FROM ("
            "SELECT review_id FROM stg_reviews GROUP BY 1 HAVING COUNT(1) > 1)"
        ).fetchone()[0]
    )
    nulls = {
        entity: _null_counts(con, f"{RAW_TABLE_PREFIX}{entity}", columns)
        for entity, columns in REQUIRED_NOT_NULL.items()
    }

    integrity_row = con.execute("SELECT * FROM v_referential_integrity").fetchone()
    integrity_columns = [description[0] for description in con.description]
    integrity = dict(zip(integrity_columns, (int(value) for value in integrity_row), strict=True))

    status_rows = con.execute(
        "SELECT order_status, COUNT(*) FROM stg_orders GROUP BY 1 ORDER BY 2 DESC"
    ).fetchall()
    date_range = con.execute(
        "SELECT MIN(purchase_date), MAX(purchase_date), COUNT(*) FROM stg_orders"
    ).fetchone()

    # Revenue must be preserved exactly through the cube aggregation.
    fact_revenue = con.execute("SELECT COALESCE(SUM(revenue), 0) FROM order_fact").fetchone()[0]
    cube_revenue = con.execute("SELECT COALESCE(SUM(revenue), 0) FROM cube").fetchone()[0]
    fact_orders = con.execute("SELECT COUNT(*) FROM order_fact").fetchone()[0]
    cube_orders = con.execute("SELECT COALESCE(SUM(orders), 0) FROM cube").fetchone()[0]

    # Order-level payment totals are reported for transparency; they need not
    # equal merchandise revenue because freight and payment rounding differ.
    payment_total = con.execute(
        "SELECT COALESCE(SUM(payment_value), 0) FROM stg_payments"
    ).fetchone()[0]
    item_total = con.execute(
        "SELECT COALESCE(SUM(price + freight_value), 0) FROM stg_order_items"
    ).fetchone()[0]

    return {
        "row_counts": counts,
        "raw_duplicate_rows": duplicates,
        "staging_duplicate_rows": staging_duplicates,
        "reused_review_ids": reused_review_ids,
        "null_counts": nulls,
        "referential_integrity": integrity,
        "order_status_distribution": {status: int(count) for status, count in status_rows},
        "orders_date_range": {
            "min": str(date_range[0]),
            "max": str(date_range[1]),
            "orders_in_window": int(date_range[2]),
        },
        "revenue_reconciliation": {
            "order_fact_revenue": round(float(fact_revenue), 2),
            "cube_revenue": round(float(cube_revenue), 2),
            "difference": round(float(fact_revenue) - float(cube_revenue), 6),
            "order_fact_rows": int(fact_orders),
            "cube_order_sum": int(cube_orders),
            "orders_difference": int(fact_orders) - int(cube_orders),
        },
        "payment_vs_item_value": {
            "payment_total": round(float(payment_total), 2),
            "item_plus_freight_total": round(float(item_total), 2),
            "difference": round(float(payment_total) - float(item_total), 2),
        },
        "checks_passed": {
            "no_duplicate_keys": all(value == 0 for value in staging_duplicates.values()),
            "raw_source_duplicates": sum(duplicates.values()),
            "no_required_nulls": all(
                value == 0 for entity in nulls.values() for value in entity.values()
            ),
            "no_orphan_foreign_keys": all(value == 0 for value in integrity.values()),
            "cube_preserves_revenue": abs(float(fact_revenue) - float(cube_revenue)) < 0.01,
            "cube_preserves_order_count": int(fact_orders) == int(cube_orders),
        },
    }


def build_database(raw_dir: Path = config.RAW_DIR) -> dict[str, Any]:
    """Full ingestion pipeline: validate, load, model and check quality."""
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    source_report = validate_sources(raw_dir)
    con = connect()
    try:
        counts = load_raw(con, raw_dir)
        for filename in ("01_staging.sql", "02_daily_segment_cube.sql", "03_kpi_tree.sql"):
            run_sql_file(con, config.SQL_DIR / filename)
        quality = quality_checks(con, counts)
    finally:
        con.close()

    report = {"source_validation": source_report, "quality": quality}
    config.QUALITY_REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    report = build_database()
    print(json.dumps(report["quality"], indent=2))


if __name__ == "__main__":
    main()
