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

# Query mode reads the shared lineitem table prepared by the harness.
# Native ODBC ingestion remains unsupported.

import json
import os
import sys
from datetime import datetime, timezone
from importlib.metadata import version as get_version
from pathlib import Path

import arrow_odbc

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import arrowodbc_helpers as helpers
import bigquery_helpers
import common_helpers


def main():
    runtime_metadata = {"git_sha": common_helpers.get_git_sha()}
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    target = bigquery_helpers.benchmark_input()
    project_id, dataset_id = target.project, target.dataset
    table_name = target.table
    runtime_metadata.update(target.metadata)

    # Authentication: Uses Application Default Credentials (ADC)
    # - Mount the host's ~/.config/gcloud into the container.
    conn = arrow_odbc.connect(
        connection_string=f"DSN={{Google BigQuery 64-bit}};Catalog={{{project_id}}};DefaultDataset={dataset_id};LargeResultsDataSetID={dataset_id};AutoCommit=1"
    )

    try:
        driver_manager_version = get_version("arrow-odbc")
    except Exception:
        driver_manager_version = "unknown"

    results_json = {
        "benchmark_run": {
            "language": "python",
            "driver_name": os.getenv("BIGQUERY_ODBC_DRIVER_NAME"),
            "driver_version": os.getenv("BIGQUERY_ODBC_DRIVER_VERSION"),
            "driver_manager_name": "arrow-odbc",
            "driver_manager_version": driver_manager_version,
            "db_name": "bigquery",
            "db_engine_version": "unknown",
            "dataset_name": f"tpch_sf{os.getenv('BENCHMARK_SCALE_FACTOR', 'unknown')}",
            "dataset_format": "arrow",
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "run_metadata": runtime_metadata,
            "db_config": None,
        },
        "measurements": [],
    }

    dataset_size = target.rows
    if benchmark_mode in ("all", "ingest"):
        raise NotImplementedError(
            "Ingest benchmark is not supported for bigquery ODBC with arrow-odbc: ingest hangs indefinitely on insert_into_table()"
        )
    if benchmark_mode in ("all", "query"):
        for _ in range(iterations):
            query_time, row_count = helpers.query_all_rows(
                conn, table_name, quote_char="`"
            )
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
