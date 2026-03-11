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


@pytest.fixture(scope="module")
def bigquery_services():
    subprocess.run(
        ["docker", "compose", "up", "-d", "--build", "--wait"],
        cwd=BENCHMARK_DIR,
        check=True,
    )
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
            " < benchmarks/bigquery_benchmarks/db-setup/create_table.sql",
        ],
        cwd=BENCHMARK_DIR,
        check=True,
    )
    yield
    try:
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
                " < benchmarks/bigquery_benchmarks/db-setup/cleanup.sql",
            ],
            cwd=BENCHMARK_DIR,
            check=True,
        )
    finally:
        subprocess.run(["docker", "compose", "down"], cwd=BENCHMARK_DIR)
