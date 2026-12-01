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

"""Prepare one dbgen database shared by DuckDB query-only connectors."""

import json
import os
import tempfile
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
QUERY_INPUT = Path("/tmp/benchmark-duckdb-query.json")
TPCH_ROWS = {"1": 6_001_215, "10": 59_986_052}


def normalized_scale(value):
    scale = Decimal(str(value))
    if not scale.is_finite() or scale <= 0:
        raise ValueError("TPC-H scale must be a positive finite number")
    return format(scale.normalize(), "f")


def prepare_query_database(path, scale):
    scale = normalized_scale(scale)
    path = Path(path).resolve()
    if path.exists():
        raise RuntimeError(f"dbgen preparation requires a fresh database: {path}")
    path.parent.mkdir(parents=True, exist_ok=True)
    import duckdb

    print(f"Generating DuckDB TPC-H SF{scale} with dbgen in {path}", flush=True)
    with duckdb.connect(str(path)) as connection:
        connection.execute("INSTALL tpch")
        connection.execute("LOAD tpch")
        connection.execute(f"CALL dbgen(sf={scale})")
        rows = connection.execute("SELECT COUNT(*) FROM lineitem").fetchone()[0]
        expected = TPCH_ROWS.get(scale)
        if expected is not None and rows != expected:
            raise RuntimeError(
                f"dbgen SF{scale} produced {rows} rows; expected {expected}"
            )
        schema = [
            {"name": row[0], "type": row[1], "nullable": row[2] == "YES"}
            for row in connection.execute("DESCRIBE lineitem").fetchall()
        ]
        version = connection.execute("SELECT version()").fetchone()[0]
        connection.execute("CHECKPOINT")
    # Publish only after the writer has closed, so connectors can open read-only.
    QUERY_INPUT.write_text(
        json.dumps(
            {
                "database": str(path),
                "scale": scale,
                "rows": rows,
                "schema": schema,
                "engine_version": version,
            }
        )
    )
    print(
        f"Prepared shared DuckDB lineitem: {rows:,} rows; schema={json.dumps(schema)}",
        flush=True,
    )
    return path


@dataclass(frozen=True)
class BenchmarkInput:
    database: str
    file_path: Path | None
    dataset_format: str
    rows: int | None = None
    metadata: dict = field(default_factory=dict)

    @property
    def preloaded(self):
        return self.file_path is None

    @property
    def table(self):
        return "lineitem" if self.preloaded else self.file_path.stem

    @property
    def adbc_options(self):
        options = {"path": self.database}
        if self.preloaded:
            options["access_mode"] = "read_only"
        return options

    def validate_rows(self, rows):
        if self.preloaded and rows != self.rows:
            raise RuntimeError(
                f"Query returned {rows} rows; shared DuckDB table has {self.rows}"
            )


def benchmark_input(supported_formats=("arrow",)):
    scale = os.environ["BENCHMARK_SCALE_FACTOR"]
    if os.getenv("BENCHMARK_MODE", "all").lower() == "query":
        if not QUERY_INPUT.is_file():
            raise RuntimeError(
                "Run query mode via pytest to prepare the shared DuckDB dbgen database"
            )
        data = json.loads(QUERY_INPUT.read_text())
        if data["scale"] != normalized_scale(scale):
            raise RuntimeError("Prepared DuckDB database scale does not match this run")
        path = Path(data["database"])
        if not path.is_file():
            raise FileNotFoundError(f"Shared DuckDB database not found: {path}")
        return BenchmarkInput(
            str(path),
            None,
            "duckdb",
            data["rows"],
            {
                "input_source": "duckdb-tpch-dbgen",
                "duckdb_database": str(path),
                "table": "lineitem",
                "table_rows": data["rows"],
                "table_schema": data["schema"],
                "generator_engine_version": data["engine_version"],
            },
        )
    dataset_format = os.getenv("DATASET_FORMAT", "arrow").lower()
    if dataset_format not in supported_formats:
        raise ValueError(f"Unsupported dataset format: {dataset_format}")
    extension = "arrows" if dataset_format == "arrow" else "tbl"
    path = ROOT / "tpch-data" / dataset_format / f"sf{scale}" / f"lineitem.{extension}"
    if not path.is_file():
        raise FileNotFoundError(f"Data file not found: {path}")
    return BenchmarkInput(":memory:", path, dataset_format)


def odbc_connection_string(database=":memory:", *, read_only=False):
    database = str(database)
    if ";" in database or "\0" in database:
        raise ValueError(
            "DuckDB database path cannot contain ODBC connection separators"
        )
    driver = os.getenv("DUCKDB_ODBC_DRIVER_PATH", "/opt/duckdb-odbc/libduckdb_odbc.so")
    options = ";access_mode=read_only" if read_only else ""
    return f"Driver={{{driver}}};Database={database}{options}"


if __name__ == "__main__":
    prepare_query_database(
        Path(tempfile.mkdtemp(prefix="benchmark-duckdb-")) / "tpch.duckdb",
        os.environ["BENCHMARK_SCALE_FACTOR"],
    )
