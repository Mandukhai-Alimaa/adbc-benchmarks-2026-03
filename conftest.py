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

REPO_ROOT = Path(__file__).parent


def pytest_addoption(parser):
    parser.addoption("--scale", default="1", help="TPC-H scale factor")
    parser.addoption("--iterations", default="1", help="Number of benchmark iterations")
    parser.addoption("--run-type", default="local", help="Run type (local/ci)")
    parser.addoption("--mode", default="all", help="Benchmark mode (all/ingest/query)")


@pytest.fixture(scope="session", autouse=True)
def benchmark_env(request):
    """Export benchmark configuration as environment variables."""
    os.environ["BENCHMARK_SCALE_FACTOR"] = request.config.getoption("--scale")
    os.environ["BENCHMARK_ITERATIONS"] = request.config.getoption("--iterations")
    os.environ["BENCHMARK_RUN_TYPE"] = request.config.getoption("--run-type")
    os.environ["BENCHMARK_MODE"] = request.config.getoption("--mode")

    # Capture git SHA on host and pass to runners
    try:
        git_sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=REPO_ROOT,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
        os.environ["BENCHMARK_GIT_SHA"] = git_sha
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass


@pytest.fixture(scope="session", autouse=True)
def register_runner(benchmark_env):
    """Register this machine as a benchmark runner (once per session)."""
    if not os.getenv("BENCHMARK_RESULT_DSN"):
        return
    subprocess.run(
        [
            "uv",
            "run",
            "result-recording/cli/benchmark_result_cli.py",
            "register-runner",
        ],
        cwd=REPO_ROOT,
        check=True,
    )
    runner_env = REPO_ROOT / "result-recording/cli/runner-env.sh"
    if runner_env.exists():
        for line in runner_env.read_text().splitlines():
            if "BENCHMARK_RUNNER_ID" in line and "=" in line:
                os.environ["BENCHMARK_RUNNER_ID"] = line.split("=", 1)[1].strip()


@pytest.fixture(scope="session", autouse=True)
def generate_data(benchmark_env, request):
    """Generate Arrow input for ingestion; query fixtures prepare their own tables."""
    if request.config.getoption("--mode").lower() == "query":
        return
    if not any(
        item.get_closest_marker("bigquery") or item.get_closest_marker("duckdb")
        for item in request.session.items
    ):
        return
    scale = request.config.getoption("--scale")
    subprocess.run(
        ["uv", "run", "tpch-data/generate_data.py", "--scale", scale],
        cwd=REPO_ROOT,
        check=True,
    )


@pytest.fixture(scope="session")
def record_result():
    """Return a callable that pipes runner JSON output to benchmark_result_cli.py."""

    def _record(stdout: str):
        subprocess.run(
            ["uv", "run", "result-recording/cli/benchmark_result_cli.py", "record"],
            input=stdout,
            text=True,
            check=True,
            cwd=REPO_ROOT,
        )

    return _record
