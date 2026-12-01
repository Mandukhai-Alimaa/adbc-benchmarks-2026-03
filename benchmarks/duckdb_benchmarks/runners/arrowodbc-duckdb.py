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
import duckdb_helpers


def main():
    runtime_metadata = {"git_sha": common_helpers.get_git_sha()}
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    scale_factor = os.environ["BENCHMARK_SCALE_FACTOR"]
    target = duckdb_helpers.benchmark_input()
    dataset_format = target.dataset_format
    file_path, table_name = target.file_path, target.table
    runtime_metadata.update(target.metadata)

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
            "dataset_name": f"tpch_sf{scale_factor}",
            "dataset_format": dataset_format,
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "run_metadata": runtime_metadata,
            "db_config": None,
        },
        "measurements": [],
    }

    # Connect to DuckDB via ODBC using direct driver path
    conn = arrow_odbc.connect(
        connection_string=duckdb_helpers.odbc_connection_string(
            target.database, read_only=target.preloaded
        )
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
    if not target.preloaded:
        with open("../db-setup/create-lineitem.sql") as f:
            create_sql = f.read()
            try:
                reader = conn.read_arrow_batches(create_sql)
                for _ in reader:
                    pass
            except Exception:
                pass

    dataset_size = target.rows
    if benchmark_mode in ("all", "ingest"):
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
            target.validate_rows(row_count)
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
