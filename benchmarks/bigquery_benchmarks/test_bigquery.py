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
@pytest.mark.cloud
@pytest.mark.bigquery
@pytest.mark.adbc
def test_bigquery_adbc_python(bigquery_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            "cd benchmarks/bigquery_benchmarks/runners && uv run adbc-bigquery.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.cloud
@pytest.mark.bigquery
def test_bigquery_sqlalchemy(bigquery_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            "cd benchmarks/bigquery_benchmarks/runners && uv run sqlalchemy-bigquery.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.cloud
@pytest.mark.bigquery
@pytest.mark.odbc
def test_bigquery_arrowodbc(bigquery_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            "cd benchmarks/bigquery_benchmarks/runners && uv run arrowodbc.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.cloud
@pytest.mark.bigquery
@pytest.mark.odbc
def test_bigquery_turbodbc(bigquery_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            "cd benchmarks/bigquery_benchmarks/runners && uv run turbodbc-bigquery.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)


@pytest.mark.slow
@pytest.mark.cloud
@pytest.mark.bigquery
@pytest.mark.odbc
def test_bigquery_pyodbc(bigquery_services, record_result):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            "cd benchmarks/bigquery_benchmarks/runners && uv run pyodbc-bigquery.py",
        ],
        capture_output=True,
        text=True,
        check=True,
        cwd=BENCHMARK_DIR,
    )
    record_result(result.stdout)
