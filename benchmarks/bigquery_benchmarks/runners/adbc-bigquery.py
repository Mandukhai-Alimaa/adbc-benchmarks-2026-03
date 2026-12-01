# Copyright 2025 Columnar Technologies Inc.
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
import bigquery_helpers
import common_helpers


def main():
    runtime_metadata = {"git_sha": common_helpers.get_git_sha()}
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    target = bigquery_helpers.benchmark_input()
    project_id, dataset_id = target.project, target.dataset
    file_path, table_name = target.file_path, target.table
    runtime_metadata.update(target.metadata)

    # Authentication: Uses Application Default Credentials (ADC)
    # - Mount the host's ~/.config/gcloud into the container.
    with dbapi.connect(
        driver="bigquery",
        db_kwargs={
            "adbc.bigquery.sql.project_id": project_id,
            "adbc.bigquery.sql.dataset_id": dataset_id,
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
            for iteration in range(iterations):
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
