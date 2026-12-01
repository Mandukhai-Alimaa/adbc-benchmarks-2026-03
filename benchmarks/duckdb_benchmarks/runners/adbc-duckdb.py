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
import duckdb_helpers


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
    runtime_metadata = {"git_sha": common_helpers.get_git_sha()}
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    scale_factor = os.environ["BENCHMARK_SCALE_FACTOR"]
    target = duckdb_helpers.benchmark_input()
    dataset_format = target.dataset_format
    file_path, table_name = target.file_path, target.table
    runtime_metadata.update(target.metadata)

    with dbapi.connect(
        driver="duckdb",
        db_kwargs=target.adbc_options,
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
                "run_metadata": runtime_metadata,
                "db_config": None,
            },
            "measurements": [],
        }

        # Create table
        if not target.preloaded:
            with open("../db-setup/create-lineitem.sql") as f:
                conn.cursor().execute(f.read())

        dataset_size = target.rows
        if benchmark_mode in ("all", "ingest"):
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
