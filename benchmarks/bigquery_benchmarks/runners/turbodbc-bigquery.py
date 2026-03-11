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

# NOTE: This runner uses ADBC for data ingestion in query mode.
# Native ODBC ingestion hangs indefinitely in cursor.executemanycolumns() call.
#
# Query mode: Uses ADBC for one-time data load, then turbodbc for query benchmarks
# Ingest/all modes: Uses native turbodbc (currently broken, kept for future fixes)


import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

# ADBC imports for ingestion in query mode
import adbc_driver_manager.dbapi as adbc_dbapi
import turbodbc

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import adbc_helpers
import common_helpers
import turbodbc_helpers as helpers


def main():
    iterations = int(os.getenv("BENCHMARK_ITERATIONS", "1"))
    benchmark_mode = os.getenv("BENCHMARK_MODE", "all").lower()

    project_id = os.getenv("BIGQUERY_PROJECT_ID")
    dataset_id = os.getenv("BIGQUERY_DATASET_ID")

    if not project_id or not dataset_id:
        raise RuntimeError(
            "BIGQUERY_PROJECT_ID and BIGQUERY_DATASET_ID environment variables must be set"
        )

    scale_factor = os.getenv("BENCHMARK_SCALE_FACTOR")
    if not scale_factor:
        raise RuntimeError("BENCHMARK_SCALE_FACTOR environment variable must be set")

    file_path = (
        Path(__file__).parent.parent.parent.parent
        / "tpch-data"
        / "arrow"
        / f"sf{scale_factor}"
        / "lineitem.arrows"
    )
    if not file_path.exists():
        raise FileNotFoundError(f"Arrow file not found: {file_path}")
    table_name = file_path.stem

    results_json = {
        "benchmark_run": {
            "language": "python",
            "driver_name": os.getenv("BIGQUERY_ODBC_DRIVER_NAME"),
            "driver_version": os.getenv("BIGQUERY_ODBC_DRIVER_VERSION"),
            "driver_manager_name": "turbodbc",
            "driver_manager_version": turbodbc.__version__,
            "db_name": "bigquery",
            "db_engine_version": "unknown",
            "dataset_name": f"tpch_sf{scale_factor}",
            "dataset_format": "arrow",
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "run_metadata": {"git_sha": common_helpers.get_git_sha()},
            "db_config": None,
        },
        "measurements": [],
    }

    # Authentication: Uses Application Default Credentials (ADC)
    # LargeResultsDataSetID is needed for non-US datasets (see https://discuss.google.dev/t/simba-odbc-driver-error-dataset-xx-was-not-found-in-location-us/96002/4)
    connection_string = f"DSN=Google BigQuery 64-bit;Catalog={project_id};DefaultDataset={dataset_id};LargeResultsDataSetID={dataset_id}"

    with helpers.create_optimized_connection(
        connection_string=connection_string
    ) as connection:
        with connection.cursor() as cursor:
            try:
                cursor.execute("SELECT @@version.version")
                version_row = cursor.fetchone()
                if version_row:
                    results_json["benchmark_run"]["db_engine_version"] = version_row[0]
            except Exception:
                pass

            dataset_size = None
            if benchmark_mode == "query":
                # Use ADBC for ingestion in query mode (native ODBC ingestion hangs)
                with adbc_dbapi.connect(
                    driver="bigquery",
                    db_kwargs={
                        "adbc.bigquery.sql.project_id": project_id,
                        "adbc.bigquery.sql.dataset_id": dataset_id,
                    },
                    autocommit=True,
                ) as adbc_conn:
                    _, ingest_rows = adbc_helpers.ingest_arrow_file(
                        adbc_conn, file_path, table_name, mode="replace"
                    )
                    dataset_size = ingest_rows
            elif benchmark_mode in ("all", "ingest"):
                raise NotImplementedError(
                    "Ingest benchmark is not supported for bigquery ODBC with turbodbc: hangs indefinitely in cursor.executemanycolumns() during ingest; use query mode only"
                )
                # for _ in range(iterations):
                #     ingest_time, ingest_rows = helpers.ingest_arrow_file(
                #         cursor, file_path, table_name
                #     )
                #     ingest_timestamp = datetime.now(timezone.utc)

                #     if dataset_size is None:
                #         dataset_size = ingest_rows

                #     results_json["measurements"].append(
                #         {
                #             "measurement_name": "ingest",
                #             "timestamp": ingest_timestamp.isoformat(),
                #             "values": [
                #                 {"value": ingest_time, "unit": "seconds"},
                #                 {"value": ingest_rows, "unit": "rows"},
                #             ],
                #         }
                #     )

            if benchmark_mode in ("all", "query"):
                for _ in range(iterations):
                    query_time, row_count = helpers.query_all_rows(
                        cursor, table_name, quote_char=""
                    )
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
