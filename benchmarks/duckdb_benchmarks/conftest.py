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
def duckdb_services():
    subprocess.run(
        ["docker", "compose", "up", "-d", "--build", "--wait"],
        cwd=BENCHMARK_DIR,
        check=True,
    )
    try:
        if os.environ["BENCHMARK_MODE"].lower() == "query":
            subprocess.run(
                [
                    "docker",
                    "compose",
                    "exec",
                    "-T",
                    "duckdb-runner",
                    "uv",
                    "run",
                    "--directory",
                    "/adbc-benchmarks",
                    "/adbc-benchmarks/helpers/duckdb_helpers.py",
                ],
                cwd=BENCHMARK_DIR,
                check=True,
            )
        yield
    finally:
        subprocess.run(["docker", "compose", "down"], cwd=BENCHMARK_DIR, check=True)
