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
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import pyarrow.ipc as ipc
import pyarrow.parquet as pq
import sqlalchemy
from google.cloud import bigquery, bigquery_storage_v1
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine

sys.path.append(str(Path(__file__).parent / "../../../helpers"))
import common_helpers


def create_connection(project_id: str, dataset_id: str) -> Engine:
    """Create SQLAlchemy engine for BigQuery"""
    connection_string = f"bigquery://{project_id}/{dataset_id}"
    return create_engine(connection_string)


def ingest_arrow_file(engine: Engine, file_path: Path, table_name: str):
    """Ingest Arrow file streaming to BigQuery via Parquet

    Note: SQLAlchemy isn't designed for bulk loading into BigQuery.
    We stream Arrow batches to a temporary Parquet file, then load to BigQuery.
    This avoids loading the full dataset into memory.
    """

    client = bigquery.Client()
    dataset_id = engine.url.database
    table_ref = f"{client.project}.{dataset_id}.{table_name}"

    start_time = time.monotonic()

    # Arrow batches to temp Parquet file
    with tempfile.NamedTemporaryFile(suffix=".parquet", delete=False) as tmp:
        tmp_path = tmp.name

        with open(file_path, "rb") as f:
            reader = ipc.open_stream(f)

            parquet_writer = None
            total_rows = 0
            for batch in reader:
                if parquet_writer is None:
                    parquet_writer = pq.ParquetWriter(tmp_path, batch.schema)
                parquet_writer.write_batch(batch)
                total_rows += batch.num_rows

            if parquet_writer:
                parquet_writer.close()

    # Load Parquet file to BigQuery
    job_config = bigquery.LoadJobConfig()
    job_config.source_format = bigquery.SourceFormat.PARQUET
    job_config.write_disposition = bigquery.WriteDisposition.WRITE_TRUNCATE

    with open(tmp_path, "rb") as f:
        job = client.load_table_from_file(f, table_ref, job_config=job_config)
        job.result()

    ingest_time = time.monotonic() - start_time

    Path(tmp_path).unlink()

    return ingest_time, total_rows


def query_all_rows(engine: Engine, table_name: str):
    """Query all rows from table and return duration and row count

    Uses raw DBAPI connection to access BigQuery's result iterator with Arrow format
    Explicitly uses BigQuery Storage Read API for efficient data streaming
    """
    raw_conn = engine.raw_connection()

    try:
        cursor = raw_conn.cursor()

        start_time = time.monotonic()

        cursor.execute(f"SELECT * FROM `{table_name}`")

        bqstorage_client = bigquery_storage_v1.BigQueryReadClient()

        # Pass bqstorage_client to explicitly use Storage Read API
        row_iterator = cursor.query_job.result()
        record_batch_iterator = row_iterator.to_arrow_iterable(
            bqstorage_client=bqstorage_client
        )

        total_rows = 0
        for batch in record_batch_iterator:
            total_rows += batch.num_rows

        query_time = time.monotonic() - start_time

        return query_time, total_rows
    finally:
        raw_conn.close()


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
            "driver_name": "sqlalchemy-bigquery",
            "driver_version": sqlalchemy.__version__,
            "driver_manager_name": None,
            "driver_manager_version": None,
            "run_metadata": {"git_sha": common_helpers.get_git_sha()},
            "db_name": "bigquery",
            "db_engine_version": "unknown",
            "dataset_name": f"tpch_sf{os.getenv('BENCHMARK_SCALE_FACTOR', 'unknown')}",
            "dataset_format": "arrow",
            "run_type": os.getenv("BENCHMARK_RUN_TYPE", "local"),
            "db_config": None,
        },
        "measurements": [],
    }

    engine = create_connection(project_id, dataset_id)

    dataset_size = None
    if benchmark_mode == "query":
        _, ingest_rows = ingest_arrow_file(engine, file_path, table_name)
        dataset_size = ingest_rows
    elif benchmark_mode in ("all", "ingest"):
        for iteration in range(iterations):
            ingest_time, ingest_rows = ingest_arrow_file(engine, file_path, table_name)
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
            query_time, row_count = query_all_rows(engine, table_name)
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
