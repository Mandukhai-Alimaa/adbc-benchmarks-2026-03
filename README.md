<!-- Copyright 2025 Columnar Technologies Inc.

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License. -->

# ADBC Benchmarks - March 2026

This repository contains benchmarks for various database systems using the TPC-H lineitem table.

## Getting Started

### Prerequisites

**Result Recording Database** (Optional): If set, benchmark results are recorded to a PostgreSQL database. If not set, results are printed to stdout instead.

If using local development, initialize the result recording database:
```bash
./result-recording/init_result_recording_db.sh
```

Then set the connection string:
```bash
export BENCHMARK_RESULT_DSN="postgresql://benchmark:benchmark123@localhost:5433/benchmark-result"
```

If using a remote database, set the connection string:
```bash
export BENCHMARK_RESULT_DSN="postgresql://user:password@host:port/database"
```

---

## Running Benchmarks

Benchmarks are run using [pytest](https://docs.pytest.org/). Each runner is a test that spins up Docker Compose services, executes the benchmark, and tears down.

**Note:** Initial Docker builds may take long time due to [turbodbc](https://turbodbc.readthedocs.io/en/latest/pages/getting_started.html#pip) compiling from source. This is a one-time cost and subsequent builds use Docker cache and complete in seconds.

**Options:**
- `--scale <factor>`: TPC-H scale factor (default: 1)
- `--iterations <num>`: Number of iterations per benchmark (default: 1)
- `--run-type <type>`: Run type label stored with results, e.g. `local`, `ci` (default: local)
- `--mode <mode>`: Benchmark mode — `all`, `ingest`, or `query` (default: all)

**Examples:**
```bash
# List all available tests
pytest --collect-only

# Run all benchmarks
pytest --scale 1

# Run a specific database
pytest -m bigquery --scale 1

# Run all ADBC tests across all databases
pytest -m adbc --scale 0.01

# Run with multiple iterations
pytest --scale 0.01 --iterations 10

# Run query benchmarks only
pytest --scale 0.01 --mode query

# Run ingest benchmarks only
pytest --scale 0.01 --mode ingest
```

In query mode, setup runs before any measured query. No ingestion measurements
are recorded, and no host-side TPC-H input is generated.

---

## Database-Specific Configuration

### BigQuery

**Required Environment Variables:**
```bash
export BIGQUERY_PROJECT_ID=your-project-id
export BIGQUERY_DATASET_ID=your-dataset-id
```

For an existing table named `lineitem_sf1`, select it for query mode:

```bash
export BIGQUERY_TABLE_NAME="lineitem_sf1"
```

`BIGQUERY_TABLE_NAME` is an unqualified table name and defaults to `lineitem`.
Docker Compose passes this setting to the benchmark container.

**Authentication:**
Before running BigQuery benchmarks, authenticate with Google Cloud:
```bash
gcloud auth login
gcloud auth application-default login
```

**Run Command:**
```bash
pytest -m bigquery --scale 1 --mode query
```

Query mode first checks
`BIGQUERY_PROJECT_ID.BIGQUERY_DATASET_ID.BIGQUERY_TABLE_NAME`.
If it exists, all connectors query it without generating or loading data. If it
is missing, the container generates TPC-H data at `--scale` and loads that table
once with ADBC before the runners start. The table is retained after the run,
including when the benchmark prepared it. Permission and connection errors
stop setup rather than trigger a replacement.

Set `--scale` to match the existing table; an existing table is reused regardless
of its size. Results include the actual row count, schema, and whether it was
reused. Query mode requires read, query-job, and Storage Read API permissions;
preparing a missing table also requires write permissions. Ingest/all modes
still recreate and delete `lineitem`, so use a dedicated dataset for those modes.

Note: arrow-odbc, turbodbc, and pyodbc require `--mode query` as ingest operations hang. If run without `--mode query`, these benchmarks will fail.
---

### DuckDB

**Run Command:**
```bash
pytest -m duckdb --scale 1
```

For query-only measurements with a TPC-H SF10 database:

```bash
pytest -m duckdb --scale 10 --iterations 7 --mode query
```

The container runs `INSTALL tpch; LOAD tpch; CALL dbgen(sf=10);` once before any
runner is timed. All connectors open the same prepared database read-only and
measure `SELECT * FROM lineitem`, fetching every row. Query mode bypasses Arrow
input generation and ingestion. Results include the table's actual schema and
row count. Ingest/all modes retain the existing Arrow ingestion workflow.

Note: arrow-odbc and turbodbc benchmarks are skipped due to DuckDB ODBC driver crashing. Can be enabled by removing the `@pytest.mark.skip` decorator from the respective test functions in test_duckdb.py.

---

## Feedback & Improvements

These benchmarks represent our current understanding of optimal usage patterns for each driver and method. However, we acknowledge that we may not be implementing the most efficient approach in all cases.

**We welcome feedback!** These benchmarks are continuously evolving and and community input is invaluable. If you have suggestions, please [open an issue](https://github.com/columnar-tech/adbc-benchmarks-2026-03/issues) with your suggestions. We're committed to making these benchmarks as accurate and representative as possible.
