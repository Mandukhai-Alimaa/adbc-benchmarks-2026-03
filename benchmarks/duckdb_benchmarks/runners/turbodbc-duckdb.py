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

# NOTE: This runner is NOT functional with DuckDB ODBC driver. The driver crashes.
# This file is kept for reference but should not be executed.

import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import turbodbc

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import common_helpers
import duckdb_helpers
import turbodbc_helpers as helpers


def main():
    runtime_metadata = {"git_sha": common_helpers.get_git_sha()}
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    scale_factor = os.environ["BENCHMARK_SCALE_FACTOR"]
    target = duckdb_helpers.benchmark_input(("arrow", "tbl"))
    dataset_format = target.dataset_format
    file_path, table_name = target.file_path, target.table
    runtime_metadata.update(target.metadata)
    if not target.preloaded:
        ingest_func = (
            helpers.ingest_arrow_file
            if dataset_format == "arrow"
            else helpers.ingest_tbl_file
        )

    results_json = {
        "benchmark_run": {
            "language": "python",
            "driver_name": os.getenv("DUCKDB_ODBC_DRIVER_NAME"),
            "driver_version": os.getenv("DUCKDB_ODBC_DRIVER_VERSION"),
            "driver_manager_name": "turbodbc",
            "driver_manager_version": turbodbc.__version__,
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

    connect_options = (
        {
            "connection_string": duckdb_helpers.odbc_connection_string(
                target.database, read_only=True
            )
        }
        if target.preloaded
        else {
            "driver": os.getenv("TURBODBC_DRIVER", "DuckDB Driver"),
            "server": "",
            "database": "",
            "uid": "",
            "pwd": "",
        }
    )
    with helpers.create_optimized_connection(**connect_options) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT version()")
            (version,) = cursor.fetchone()
            results_json["benchmark_run"]["db_engine_version"] = version

            if not target.preloaded:
                with open("../db-setup/create-lineitem.sql") as f:
                    cursor.execute(f.read())

            dataset_size = target.rows
            if benchmark_mode in ("all", "ingest"):
                for _ in range(iterations):
                    ingest_time, ingest_rows = ingest_func(
                        cursor, file_path, table_name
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
                    query_time, row_count = helpers.query_all_rows(cursor, table_name)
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
