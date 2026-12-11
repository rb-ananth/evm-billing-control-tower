"""Load processed CSVs into DuckDB warehouse and build analytical SQL views."""

from __future__ import annotations

from pathlib import Path

import duckdb

LOAD_ORDER = [
    "dim_project",
    "dim_contractor",
    "dim_work_category",
    "dim_date",
    "fact_baseline_plan",
    "fact_ra_billing",
    "fact_physical_progress",
]


def build_warehouse(
    db_path: Path,
    sql_dir: Path,
    processed_dir: Path,
) -> dict[str, int]:
    """Create schema, load CSVs into DuckDB, and create analytical views."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    schema_sql = (sql_dir / "01_schema.sql").read_text(encoding="utf-8")
    views_sql = (sql_dir / "02_analytics_views.sql").read_text(encoding="utf-8")

    con = duckdb.connect(str(db_path))
    try:
        con.execute(schema_sql)
        row_counts: dict[str, int] = {}
        for table in LOAD_ORDER:
            csv_path = processed_dir / f"{table}.csv"
            if not csv_path.exists():
                raise FileNotFoundError(f"Missing processed CSV: {csv_path}")
            con.execute(
                f"INSERT INTO {table} SELECT * FROM read_csv_auto(?, header=true)",
                [str(csv_path)],
            )
            count = con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
            row_counts[table] = int(count)

        con.execute(views_sql)

        for view_name in (
            "vw_monthly_evm_s_curve",
            "vw_billing_reconciliation",
            "vw_risk_watchlist",
        ):
            v_count = con.execute(f"SELECT COUNT(*) FROM {view_name}").fetchone()[0]
            row_counts[view_name] = int(v_count)
    finally:
        con.close()

    return row_counts


def main() -> None:
    """CLI entry point to rebuild the DuckDB warehouse."""
    project_root = Path(__file__).resolve().parent.parent
    counts = build_warehouse(
        db_path=project_root / "data" / "evm_warehouse.duckdb",
        sql_dir=project_root / "sql",
        processed_dir=project_root / "data" / "processed",
    )
    for obj_name, cnt in counts.items():
        print(f"Loaded/Verified {obj_name}: {cnt:,} rows")


if __name__ == "__main__":
    main()
