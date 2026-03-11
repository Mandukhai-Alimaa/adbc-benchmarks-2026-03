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


import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import adbc_driver_manager
import adbc_driver_manager.dbapi as dbapi

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import adbc_helpers as helpers
import common_helpers


def ingest_and_count(conn, file_path, table_name):
    """Ingest data and return time and row count"""
    # Drop and recreate table, then use mode="create"
    with conn.cursor() as cursor:
        cursor.execute(f"DROP TABLE IF EXISTS {table_name}")

    # Use mode="create" which creates the table from the Arrow schema
    ingest_time, _ = helpers.ingest_arrow_file(
        conn, file_path, table_name, mode="create"
    )
    # Get actual row count (DuckDB ADBC doesn't return count from adbc_ingest)
    with conn.cursor() as cursor:
        cursor.execute(f"SELECT COUNT(*) FROM {table_name}")
        row_count = cursor.fetchone()[0]
    return ingest_time, row_count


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
        raise ValueError(f"Unsupported dataset format: {dataset_format}")

    if not file_path.exists():
        raise FileNotFoundError(f"Data file not found: {file_path}")

    table_name = file_path.stem

    with dbapi.connect(
        driver="duckdb",
        db_kwargs={
            "path": ":memory:",
        },
        autocommit=True,
    ) as conn:
        driver_info = helpers.get_driver_info(conn)

        results_json = {
            "benchmark_run": {
                "language": "python",
                "driver_name": driver_info["driver_name"],
                "driver_version": driver_info["driver_version"],
                "driver_manager_name": "adbc_driver_manager",
                "driver_manager_version": adbc_driver_manager.__version__,
                "db_name": driver_info["db_name"],
                "db_engine_version": driver_info["db_engine_version"],
                "dataset_name": f"tpch_sf{scale_factor}",
                "dataset_format": dataset_format,
                "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
                "run_metadata": {"git_sha": common_helpers.get_git_sha()},
                "db_config": None,
            },
            "measurements": [],
        }

        # Create table
        with open("../db-setup/create-lineitem.sql") as f:
            conn.cursor().execute(f.read())

        dataset_size = None
        if benchmark_mode == "query":
            _, dataset_size = ingest_and_count(conn, file_path, table_name)
        elif benchmark_mode in ("all", "ingest"):
            for _ in range(iterations):
                ingest_time, ingest_rows = ingest_and_count(conn, file_path, table_name)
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
