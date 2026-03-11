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

import pyarrow as pa
import pyarrow.ipc as ipc


def ingest_arrow_file(cursor, file_path, table_name):
    """Ingest Arrow file using pyodbc

    Args:
        cursor: pyodbc cursor
        file_path: Path to Arrow file
        table_name: Target table name

    Returns:
        tuple: (ingest_time, ingest_rows)
    """
    # Truncate table before ingesting new data
    cursor.execute(f"TRUNCATE TABLE {table_name}")

    start_time = time.monotonic()
    total_rows = 0

    with open(file_path, "rb") as f:
        reader = ipc.open_stream(f)

        num_columns = len(reader.schema)
        placeholders = ", ".join(["?"] * num_columns)
        insert_query = f"INSERT INTO {table_name} VALUES ({placeholders})"

        for batch in reader:
            rows = [list(row.values()) for row in batch.to_pylist()]
            cursor.executemany(insert_query, rows)
            total_rows += batch.num_rows

    ingest_time = time.monotonic() - start_time
    return ingest_time, total_rows


def query_all_rows(cursor, table_name, batch_size=100000):
    """Query all rows from table and return duration and row count.

    Args:
        cursor: pyodbc cursor
        table_name: Table to query
        batch_size: Rows to fetch per batch (default 100000)

    Returns:
        tuple: (query_time, row_count)
    """
    start_time = time.monotonic()

    cursor.execute(f"SELECT * FROM {table_name}")

    # Set arraysize for optimal batch fetching
    cursor.arraysize = batch_size

    # Get column names
    column_names = [desc[0] for desc in cursor.description]

    # Fetch in batches and convert to Arrow
    total_rows = 0
    while True:
        rows = cursor.fetchmany(batch_size)
        if not rows:
            break

        # Convert batch to Arrow to materialize the data
        data_dict = {
            col: [row[i] for row in rows] for i, col in enumerate(column_names)
        }
        batch = pa.RecordBatch.from_pydict(data_dict)
        total_rows += batch.num_rows

    query_time = time.monotonic() - start_time
    return query_time, total_rows


def ingest_tbl_file(cursor, file_path, table_name):
    """Ingest TBL file by reading as delimited text and using executemany for bulk insert

    Processes data in batches to avoid loading entire file into memory.

    Args:
        cursor: pyodbc cursor
        file_path: Path to TBL file
        table_name: Target table name

    Returns:
        tuple: (ingest_time, ingest_rows)
    """
    # Truncate table before ingesting new data
    cursor.execute(f"TRUNCATE TABLE {table_name}")

    batch_size = 10000  # Process 10k rows at a time
    batch_values = []
    total_rows = 0
    insert_query = None

    start_time = time.monotonic()

    with open(file_path, "r") as f:
        for line in f:
            line = line.strip()
            if line:
                # Remove trailing | if present
                if line.endswith("|"):
                    line = line[:-1]

                # Split by pipe and prepare values
                values = line.split("|")
                batch_values.append(values)

                # Set up insert query on first row
                if insert_query is None:
                    placeholders = ", ".join(["?" for _ in range(len(values))])
                    insert_query = f"INSERT INTO {table_name} VALUES ({placeholders})"

                # Insert batch when it reaches batch_size
                if len(batch_values) >= batch_size:
                    cursor.executemany(insert_query, batch_values)
                    total_rows += len(batch_values)
                    batch_values = []

        # Insert remaining rows
        if batch_values:
            cursor.executemany(insert_query, batch_values)
            total_rows += len(batch_values)

    ingest_time = time.monotonic() - start_time

    return ingest_time, total_rows
