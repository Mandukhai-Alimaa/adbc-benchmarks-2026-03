# Copyright 2026 Columnar Technologies Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

# NOTE: This runner is NOT functional with DuckDB ODBC driver.
# arrow-odbc panics when setting statement attributes:
#   thread '<unnamed>' panicked at arrow-odbc-21.1.1/src/reader/odbc_reader.rs:415:63:
#   called `Result::unwrap()` on an `Err` value: NoDiagnostics { function: "SQLSetStmtAttr" }
#
# This file is kept for documentation purposes only.

import json
import os
import sys
from datetime import datetime, timezone
from importlib.metadata import version as get_version
from pathlib import Path

import arrow_odbc

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import arrowodbc_helpers as helpers
import common_helpers


def main():
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    dataset_format = os.getenv("DATASET_FORMAT", "arrow").lower()

    scale_factor = os.getenv("BENCHMARK_SCALE_FACTOR")
    if not scale_factor:
        raise RuntimeError("BENCHMARK_SCALE_FACTOR environment variable must be set")

    data_dir = Path(__file__).parent.parent.parent.parent / "tpch-data"
    if dataset_format == "arrow":
        file_path = data_dir / "arrow" / f"sf{scale_factor}" / "lineitem.arrows"
    else:
        raise ValueError(
            f"arrow-odbc only supports arrow format, got: {dataset_format}"
        )

    if not file_path.exists():
        raise FileNotFoundError(f"Data file not found: {file_path}")

    table_name = file_path.stem

    try:
        driver_manager_version = get_version("arrow-odbc")
    except Exception:
        driver_manager_version = "unknown"

    results_json = {
        "benchmark_run": {
            "language": "python",
            "driver_name": os.getenv("DUCKDB_ODBC_DRIVER_NAME"),
            "driver_version": os.getenv("DUCKDB_ODBC_DRIVER_VERSION"),
            "driver_manager_name": "arrow-odbc",
            "driver_manager_version": driver_manager_version,
            "db_name": "duckdb",
            "db_engine_version": "unknown",
            "dataset_name": f"tpch_sf{os.getenv('BENCHMARK_SCALE_FACTOR', 'unknown')}",
            "dataset_format": dataset_format,
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "run_metadata": {"git_sha": common_helpers.get_git_sha()},
            "db_config": None,
        },
        "measurements": [],
    }

    # Connect to DuckDB via ODBC using direct driver path
    conn = arrow_odbc.connect(
        connection_string="Driver=/opt/duckdb-odbc/libduckdb_odbc.so;Database=:memory:"
    )

    # Get DuckDB version
    try:
        reader = conn.read_arrow_batches("SELECT version()")
        for batch in reader:
            if batch.num_rows > 0:
                version = batch.column(0)[0].as_py()
                results_json["benchmark_run"]["db_engine_version"] = version
                break
    except Exception:
        pass

    # Create table
    with open("../db-setup/create-lineitem.sql") as f:
        create_sql = f.read()
        try:
            reader = conn.read_arrow_batches(create_sql)
            for _ in reader:
                pass
        except Exception:
            pass

    dataset_size = None
    if benchmark_mode == "query":
        _, ingest_rows = helpers.ingest_arrow_file(conn, file_path, table_name)
        dataset_size = ingest_rows
    elif benchmark_mode in ("all", "ingest"):
        for _ in range(iterations):
            ingest_time, ingest_rows = helpers.ingest_arrow_file(
                conn, file_path, table_name
            )
            ingest_timestamp = datetime.now(timezone.utc)

            if dataset_size is None:
                dataset_size = ingest_rows

            results_json["measurements"].append(
                {
                    "measurement_name": "ingest",
                    "timestamp": ingest_timestamp.isoformat(),
                    "values": [
                        {"value": ingest_time, "unit": "seconds"},
                        {"value": ingest_rows, "unit": "rows"},
                    ],
                }
            )

    if benchmark_mode in ("all", "query"):
        for _ in range(iterations):
            query_time, row_count = helpers.query_all_rows(conn, table_name)
            query_timestamp = datetime.now(timezone.utc)

            results_json["measurements"].append(
                {
                    "measurement_name": "query",
                    "timestamp": query_timestamp.isoformat(),
                    "values": [
                        {"value": query_time, "unit": "seconds"},
                        {"value": row_count, "unit": "rows"},
                    ],
                }
            )

    results_json["benchmark_run"]["dataset_size"] = dataset_size

    print(json.dumps(results_json))


if __name__ == "__main__":
    main()
