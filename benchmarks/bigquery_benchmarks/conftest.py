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

import os
import subprocess
from pathlib import Path

import pytest

BENCHMARK_DIR = Path(__file__).parent


def run_table_sql(filename):
    project_id = os.environ["BIGQUERY_PROJECT_ID"]
    dataset_id = os.environ["BIGQUERY_DATASET_ID"]
    subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "bigquery-runner",
            "bash",
            "-c",
            f'bq query --use_legacy_sql=false --dataset_id="{project_id}:{dataset_id}"'
            f" --project_id={project_id}"
            f" < benchmarks/bigquery_benchmarks/db-setup/{filename}",
        ],
        cwd=BENCHMARK_DIR,
        check=True,
    )


@pytest.fixture(scope="module")
def bigquery_services():
    subprocess.run(
        ["docker", "compose", "up", "-d", "--build", "--wait"],
        cwd=BENCHMARK_DIR,
        check=True,
    )
    query_only = os.environ["BENCHMARK_MODE"].lower() == "query"
    try:
        if query_only:
            subprocess.run(
                [
                    "docker",
                    "compose",
                    "exec",
                    "-T",
                    "bigquery-runner",
                    "uv",
                    "run",
                    "/adbc-benchmarks/helpers/bigquery_helpers.py",
                ],
                cwd=BENCHMARK_DIR,
                check=True,
            )
        else:
            run_table_sql("create_table.sql")
        yield
    finally:
        try:
            if not query_only:
                run_table_sql("cleanup.sql")
        finally:
            subprocess.run(["docker", "compose", "down"], cwd=BENCHMARK_DIR, check=True)
