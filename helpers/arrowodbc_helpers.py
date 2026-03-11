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

import time

import pyarrow.ipc as ipc


def ingest_arrow_file(conn, file_path, table_name, mode="replace"):
    """Ingest Arrow file using arrowodbc.

    Args:
        conn: arrowodbc connection
        file_path: Path to Arrow file
        table_name: Target table name
        mode: ADBC ingest mode ("replace" or "append")

    Returns:
        tuple: (ingest_time, ingest_rows)
    """
    # TODO: handle replace/append
    with open(file_path, "rb") as f:
        reader = ipc.open_stream(f)
        rows_ingested = 0
        for batch in reader:
            rows_ingested += batch.num_rows

    with open(file_path, "rb") as f:
        reader = ipc.open_stream(f)
        start_time = time.monotonic()
        conn.insert_into_table(chunk_size=100, table=table_name, reader=reader)
        ingest_time = time.monotonic() - start_time
    return ingest_time, rows_ingested


def query_all_rows(conn, table_name, quote_char='"'):
    """Query all rows from table and return duration and row count

    Args:
        conn: arrowodbc connection
        table_name: Table to query
        quote_char: Character to quote identifiers

    Returns:
        tuple: (query_time, row_count)
    """
    start_time = time.monotonic()
    reader = conn.read_arrow_batches(
        query=f"SELECT * FROM {quote_char}{table_name}{quote_char}",
        batch_size=100000,  # Optimal batch size for this workload
        max_bytes_per_batch=1073741824,  # 1 GiB for massive payloads
        fetch_concurrently=True,  # Overlap I/O and CPU
        max_text_size=256,  # Optimal: tighten buffers to fit more rows per batch
        falliable_allocations=False,  # Minor speed boost by skipping safety checks
    )
    total_rows = 0
    for batch in reader:
        total_rows += batch.num_rows
    query_time = time.monotonic() - start_time
    return query_time, total_rows
