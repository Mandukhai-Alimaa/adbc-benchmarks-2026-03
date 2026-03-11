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
import time
from datetime import datetime, timezone
from pathlib import Path

import duckdb
import pyarrow.ipc as ipc

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import common_helpers


def ingest_arrow_file(conn, file_path, table_name):
    """Ingest Arrow file using DuckDB's zero-copy Arrow integration.

    Args:
        conn: DuckDB connection
        file_path: Path to Arrow file
        table_name: Target table name

    Returns:
        tuple: (ingest_time, ingest_rows)
    """
    conn.execute(f"TRUNCATE TABLE {table_name}")

    start_time = time.monotonic()

    with open(file_path, "rb") as f:
        reader = ipc.open_stream(f)
        arrow_table = reader.read_all()  # noqa: F841 - DuckDB references this variable in SQL

    conn.execute(f"INSERT INTO {table_name} SELECT * FROM arrow_table")

    ingest_time = time.monotonic() - start_time

    result = conn.execute(f"SELECT COUNT(*) FROM {table_name}").fetchone()
    row_count = result[0]

    return ingest_time, row_count


def query_all_rows(conn, table_name):
    """Query all rows from table and return duration and row count.

    Args:
        conn: DuckDB connection
        table_name: Table to query

    Returns:
        tuple: (query_time, row_count)
    """
    start_time = time.monotonic()

    reader = conn.execute(f"SELECT * FROM {table_name}").fetch_record_batch()

    total_rows = 0
    for batch in reader:
        total_rows += batch.num_rows

    query_time = time.monotonic() - start_time

    return query_time, total_rows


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

    conn = duckdb.connect(":memory:")

    db_version = conn.execute("SELECT version()").fetchone()[0]

    results_json = {
        "benchmark_run": {
            "language": "python",
            "driver_name": "duckdb-python",
            "driver_version": duckdb.__version__,
            "driver_manager_name": None,
            "driver_manager_version": None,
            "run_metadata": {"git_sha": common_helpers.get_git_sha()},
            "db_name": "DuckDB",
            "db_engine_version": db_version,
            "dataset_name": f"tpch_sf{scale_factor}",
            "dataset_format": dataset_format,
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "db_config": None,
        },
        "measurements": [],
    }

    with open("../db-setup/create-lineitem.sql") as f:
        conn.execute(f.read())

    dataset_size = None
    if benchmark_mode == "query":
        _, dataset_size = ingest_arrow_file(conn, file_path, table_name)
    elif benchmark_mode in ("all", "ingest"):
        for _ in range(iterations):
            ingest_time, ingest_rows = ingest_arrow_file(conn, file_path, table_name)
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
            query_time, row_count = query_all_rows(conn, table_name)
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

    conn.close()

    print(json.dumps(results_json))


if __name__ == "__main__":
    main()
