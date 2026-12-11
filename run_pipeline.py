"""End-to-end pipeline runner: data generation -> DuckDB load -> SQL views -> pytest."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from src.db_loader import build_warehouse
from src.generate_data import generate_datasets


def main() -> int:
    """Execute the full EVM & Billing Control Tower pipeline."""
    root = Path(__file__).resolve().parent
    processed_dir = root / "data" / "processed"
    db_path = root / "data" / "evm_warehouse.duckdb"
    sql_dir = root / "sql"

    print("[1/4] Generating synthetic construction EVM & RA billing datasets...")
    datasets = generate_datasets(processed_dir, seed=42)
    for name, df in datasets.items():
        print(f"  - {name}: {len(df):,} rows")

    print("[2/4] Building DuckDB star schema, loading CSVs, and creating SQL views...")
    counts = build_warehouse(db_path=db_path, sql_dir=sql_dir, processed_dir=processed_dir)
    for obj_name, count in counts.items():
        print(f"  - {obj_name}: {count:,} rows")

    print("[3/4] Running pytest validation & reconciliation suite...")
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-v"],
        cwd=str(root),
        check=False,
    )
    if result.returncode != 0:
        print("[ERROR] Validation suite failed!")
        return result.returncode

    print("[4/4] Pipeline completed cleanly. Warehouse ready at:", db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
