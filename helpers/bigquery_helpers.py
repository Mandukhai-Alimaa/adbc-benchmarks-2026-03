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

"""Prepare one BigQuery lineitem table before query-only runners start."""

import json
import math
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERY_INPUT = Path("/tmp/benchmark-bigquery-query.json")


def table_parts(value):
    parts = value.split(".")
    if len(parts) != 3 or any(
        not re.fullmatch(r"[A-Za-z0-9_-]+", part) for part in parts
    ):
        raise ValueError("Expected an unquoted project.dataset.table identifier")
    return tuple(parts)


def input_path():
    scale = float(os.environ["BENCHMARK_SCALE_FACTOR"])
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError("TPC-H scale must be a positive finite number")
    scale = str(int(scale)) if scale.is_integer() else str(scale)
    return ROOT / "tpch-data/arrow" / f"sf{scale}" / "lineitem.arrows"


def query_table_id():
    name = os.getenv("BIGQUERY_TABLE_NAME") or "lineitem"
    table_id = f"{os.environ['BIGQUERY_PROJECT_ID']}.{os.environ['BIGQUERY_DATASET_ID']}.{name}"
    table_parts(table_id)
    return table_id


def prepare_query_table(client, generate, load, not_found):
    """Reuse an existing table, loading once only when get_table returns NotFound."""
    table_id = query_table_id()
    try:
        table = client.get_table(table_id)
        reused = True
    except not_found:
        generate()
        load()
        table = client.get_table(table_id)
        reused = False
    data = {
        "table": table_id,
        "rows": table.num_rows,
        "reused": reused,
        "schema": [field.to_api_repr() for field in table.schema],
    }
    QUERY_INPUT.write_text(json.dumps(data))
    print(
        f"{'Reusing' if reused else 'Prepared'} {table_id}: {table.num_rows:,} rows",
        flush=True,
    )
    return data


@dataclass(frozen=True)
class BenchmarkInput:
    project: str
    dataset: str
    table: str
    file_path: Path | None
    rows: int | None = None
    metadata: dict = field(default_factory=dict)

    @property
    def preloaded(self):
        return self.file_path is None

    def validate_rows(self, rows):
        if self.preloaded and rows != self.rows:
            raise RuntimeError(
                f"Query returned {rows} rows; prepared BigQuery table has {self.rows}"
            )


def benchmark_input():
    if os.getenv("BENCHMARK_MODE", "all").lower() == "query":
        if not QUERY_INPUT.is_file():
            raise RuntimeError(
                "Run query mode via pytest to prepare the BigQuery table"
            )
        data = json.loads(QUERY_INPUT.read_text())
        project, dataset, _ = table_parts(data["table"])
        return BenchmarkInput(
            project,
            dataset,
            data["table"],
            None,
            data["rows"],
            {
                "input_source": "preloaded-bigquery-table",
                "table": data["table"],
                "table_rows": data["rows"],
                "table_reused": data["reused"],
                "table_schema": data["schema"],
            },
        )
    project = os.environ["BIGQUERY_PROJECT_ID"]
    dataset = os.environ["BIGQUERY_DATASET_ID"]
    path = input_path()
    if not path.is_file():
        raise FileNotFoundError(f"Arrow file not found: {path}")
    return BenchmarkInput(project, dataset, path.stem, path)


def generate_input():
    subprocess.run(
        [
            sys.executable,
            str(ROOT / "tpch-data/generate_data.py"),
            "--scale",
            os.environ["BENCHMARK_SCALE_FACTOR"],
        ],
        cwd=ROOT,
        check=True,
    )


def load_query_table():
    import adbc_driver_manager.dbapi as dbapi
    import pyarrow.ipc as ipc

    _, _, table_name = table_parts(query_table_id())
    with dbapi.connect(
        driver="bigquery",
        db_kwargs={
            "adbc.bigquery.sql.project_id": os.environ["BIGQUERY_PROJECT_ID"],
            "adbc.bigquery.sql.dataset_id": os.environ["BIGQUERY_DATASET_ID"],
        },
        autocommit=True,
    ) as connection:
        with connection.cursor() as cursor:
            with input_path().open("rb") as stream:
                # Fail rather than replace a table created concurrently by another run.
                cursor.adbc_ingest(table_name, ipc.open_stream(stream), mode="create")


if __name__ == "__main__":
    from google.api_core.exceptions import NotFound
    from google.cloud import bigquery

    with bigquery.Client(project=os.environ["BIGQUERY_PROJECT_ID"]) as client:
        prepare_query_table(client, generate_input, load_query_table, NotFound)
