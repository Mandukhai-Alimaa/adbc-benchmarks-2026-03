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

import subprocess
from pathlib import Path

import pytest

BENCHMARK_DIR = Path(__file__).parent


@pytest.mark.slow
@pytest.mark.local
@pytest.mark.duckdb
@pytest.mark.adbc
def test_duckdb_adbc(duckdb_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "duckdb-runner",
            "bash",
            "-c",
            "cd runners && uv run adbc-duckdb.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.local
@pytest.mark.duckdb
def test_duckdb_python(duckdb_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "duckdb-runner",
            "bash",
            "-c",
            "cd runners && uv run duckdb-python.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.local
@pytest.mark.duckdb
@pytest.mark.odbc
def test_duckdb_pyodbc(duckdb_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "duckdb-runner",
            "bash",
            "-c",
            "cd runners && uv run pyodbc-duckdb.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.local
@pytest.mark.duckdb
@pytest.mark.odbc
@pytest.mark.skip(reason="crashes with segmentation fault on DuckDB ODBC driver")
def test_duckdb_turbodbc(duckdb_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "duckdb-runner",
            "bash",
            "-c",
            "cd runners && uv run turbodbc-duckdb.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.local
@pytest.mark.duckdb
@pytest.mark.odbc
@pytest.mark.skip(reason="panics with SQLSetStmtAttr error on DuckDB ODBC driver")
def test_duckdb_arrowodbc(duckdb_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "duckdb-runner",
            "bash",
            "-c",
            "cd runners && uv run arrowodbc-duckdb.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)
