#!/usr/bin/env python3

# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "click>=8.0.0",
#     "pydantic>=2.0.0",
#     "psutil>=5.8.0",
#     "adbc-driver-postgresql>=0.8.0",
#     "adbc-driver-manager>=0.8.0",
#     "pyarrow>=14.0.0",
# ]
# ///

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

"""
Benchmark Result Recording CLI

A command-line tool for recording benchmark results to a PostgreSQL database.
Consolidates runner registration and result recording logic.
"""

import json
import os
import platform
import re
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

import click
import psutil
import pyarrow as pa
from adbc_driver_manager import dbapi
from pydantic import BaseModel, Field

RUNNER_ENV_FILE = "result-recording/cli/runner-env.sh"

### json schemas to expect


class MeasurementValue(BaseModel):
    """A single measurement value with unit"""

    value: float
    unit: str


class Measurement(BaseModel):
    """A measurement with multiple value-unit pairs"""

    measurement_name: str
    values: List[MeasurementValue] = Field(..., min_length=1)
    timestamp: str


class BenchmarkRun(BaseModel):
    """Metadata for a benchmark run"""

    language: str
    driver_name: str
    driver_version: str
    driver_manager_name: Optional[str] = None
    driver_manager_version: Optional[str] = None
    db_name: str
    db_engine_version: str
    dataset_name: str
    dataset_format: str
    dataset_size: int
    run_type: str = "local"
    run_metadata: Optional[Dict[str, Any]] = None
    db_config: Optional[Dict[str, Any]] = None


class BenchmarkInput(BaseModel):
    """Complete benchmark input schema"""

    benchmark_run: BenchmarkRun
    measurements: List[Measurement] = Field(..., min_length=1)


# capture system information
class RunnerInfo(BaseModel):
    """System information for a benchmark runner"""

    os: str
    cpu_cores: int
    total_mem_bytes: int
    cpu_model: str
    disk_type: str
    disk_total_bytes: int
    network_mbps: float = 0.0
    network_latency_ms: float = 0.0


def get_disk_type() -> str:
    """Determine disk type (SSD or HDD) for the root partition."""
    if platform.system() == "Darwin":
        try:
            result = subprocess.run(
                ["system_profiler", "SPStorageDataType", "-json"],
                capture_output=True,
                text=True,
                check=True,
            )
            data = json.loads(result.stdout)
            storage_data = data.get("SPStorageDataType", [])
            for item in storage_data:
                drive_info = item.get("physical_drive", {})
                medium_type = drive_info.get("medium_type")
                if medium_type == "ssd":
                    return "SSD"
                if medium_type == "hdd":
                    return "HDD"
        except (subprocess.CalledProcessError, json.JSONDecodeError, KeyError):
            pass

    elif platform.system() == "Linux":
        for part in psutil.disk_partitions():
            if part.mountpoint == "/":
                device = os.path.basename(part.device)
                block_dev = re.sub(r"p?[0-9]+$", "", device)
                rotational_file = f"/sys/block/{block_dev}/queue/rotational"
                if os.path.exists(rotational_file):
                    with open(rotational_file, "r") as f:
                        val = f.read().strip()
                        if val == "0":
                            return "SSD"
                        if val == "1":
                            return "HDD"

    return "Unknown"


def get_network_mbps() -> float:
    """Get the link speed of the primary active network interface."""
    stats = psutil.net_if_stats()
    for iface, addrs in psutil.net_if_addrs().items():
        if iface == "lo" or not (iface in stats and stats[iface].isup):
            continue

        if any(addr.family == 2 for addr in addrs):  # AF_INET = 2
            speed = stats[iface].speed
            if speed > 0:
                return float(speed)

    if platform.system() == "Darwin":
        try:
            result_wifi = subprocess.run(
                ["system_profiler", "SPAirPortDataType"],
                capture_output=True,
                text=True,
                check=True,
            )
            for line in result_wifi.stdout.split("\n"):
                line = line.strip()
                if line.startswith("Transmit Rate:"):
                    rate = float(line.split(":")[1].strip())
                    return rate
        except (subprocess.CalledProcessError, ValueError, IndexError):
            pass

    return 0.0


def get_network_latency(db_uri: str) -> float:
    """Get the RTT latency to the database by timing a 'SELECT 1'."""
    try:
        with dbapi.connect(driver="postgresql", db_kwargs={"uri": db_uri}) as conn:
            with conn.cursor() as cur:
                start_time = time.perf_counter()
                cur.execute("SELECT 1")
                cur.fetchone()
                end_time = time.perf_counter()
            return (end_time - start_time) * 1000  # milliseconds
    except Exception:
        return 0.0


def capture_runner_info(db_uri: str) -> RunnerInfo:
    """Capture system information for the current runner."""
    os_name = platform.system().lower()
    cpu_cores = psutil.cpu_count(logical=True)
    memory = psutil.virtual_memory()
    total_mem_bytes = memory.total

    # CPU model
    cpu_model = platform.processor() or "Unknown"
    if platform.system() == "Linux":
        try:
            with open("/proc/cpuinfo", "r") as f:
                for line in f:
                    if line.startswith("model name"):
                        cpu_model = line.split(":", 1)[1].strip()
                        break
        except FileNotFoundError:
            pass
    elif platform.system() == "Darwin":
        try:
            cpu_model = (
                subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"])
                .decode()
                .strip()
            )
        except subprocess.CalledProcessError:
            pass

    # Disk info
    disk_usage = psutil.disk_usage("/")
    disk_total_bytes = disk_usage.total
    disk_type = get_disk_type()

    # Network info
    network_mbps = get_network_mbps()
    network_latency_ms = get_network_latency(db_uri)

    return RunnerInfo(
        os=os_name,
        cpu_cores=cpu_cores,
        total_mem_bytes=total_mem_bytes,
        cpu_model=cpu_model,
        disk_type=disk_type,
        disk_total_bytes=disk_total_bytes,
        network_mbps=network_mbps,
        network_latency_ms=network_latency_ms,
    )


def create_runner(db_uri: str, info: RunnerInfo) -> str:
    """Create a new runner in the database and return its ID."""
    with dbapi.connect(driver="postgresql", db_kwargs={"uri": db_uri}) as conn:
        with conn.cursor() as cur:
            insert_sql = """
                INSERT INTO runner (
                    os, cpu_cores, total_mem_bytes, cpu_model,
                    disk_type, disk_total_bytes, network_mbps,
                    network_latency_ms
                )
                VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
                RETURNING runner_id::TEXT
            """
            params = (
                info.os,
                info.cpu_cores,
                info.total_mem_bytes,
                info.cpu_model,
                info.disk_type,
                info.disk_total_bytes,
                info.network_mbps,
                info.network_latency_ms,
            )
            cur.execute(insert_sql, params)
            runner_id = cur.fetchone()[0]
            conn.commit()
            return runner_id


def read_runner_id_from_file() -> Optional[str]:
    """Read runner ID from runner-env.sh file if it exists."""
    if not os.path.exists(RUNNER_ENV_FILE):
        return None

    try:
        with open(RUNNER_ENV_FILE, "r") as f:
            content = f.read()
            for line in content.split("\n"):
                if "BENCHMARK_RUNNER_ID" in line:
                    parts = line.split("=")
                    if len(parts) == 2:
                        return parts[1].strip()
    except Exception:
        return None

    return None


def write_runner_id_to_file(runner_id: str):
    """Write runner ID to runner-env.sh file."""
    with open(RUNNER_ENV_FILE, "w") as f:
        f.write(f"export BENCHMARK_RUNNER_ID={runner_id}\n")


def runner_exists_in_db(db_uri: str, runner_id: str) -> bool:
    """Check if a runner ID exists in the database."""
    try:
        with dbapi.connect(driver="postgresql", db_kwargs={"uri": db_uri}) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT COUNT(*) FROM runner WHERE runner_id = $1::UUID",
                    (runner_id,),
                )
                count = cur.fetchone()[0]
                return count > 0
    except Exception:
        return False


### record benchmark results


def record_benchmark(
    db_uri: str, benchmark_input: BenchmarkInput, runner_id: str
) -> str:
    """Record benchmark results to the database. Returns the run_id."""
    with dbapi.connect(driver="postgresql", db_kwargs={"uri": db_uri}) as conn:
        conn.autocommit = False

        with conn.cursor() as cur:
            run = benchmark_input.benchmark_run

            run_sql = """
                INSERT INTO benchmark_run (
                    runner_id, run_type, language, driver_name,
                    driver_version, driver_manager_name, driver_manager_version,
                    db_name, db_engine_version,
                    dataset_name, dataset_size, dataset_format,
                    db_config, run_metadata
                ) VALUES (
                    $1::UUID, $2, $3, $4, $5,
                    $6, $7,
                    $8, $9,
                    $10, $11, $12, $13::JSONB, $14::JSONB
                ) RETURNING run_id::TEXT
            """

            # pa.scalar(None, pa.string()) is used instead of plain None for nullable
            # parameters due to https://github.com/apache/arrow-adbc/issues/3549
            params = (
                runner_id,
                run.run_type,
                run.language,
                run.driver_name,
                run.driver_version,
                run.driver_manager_name
                if run.driver_manager_name is not None
                else pa.scalar(None, pa.string()),
                run.driver_manager_version
                if run.driver_manager_version is not None
                else pa.scalar(None, pa.string()),
                run.db_name,
                run.db_engine_version,
                run.dataset_name,
                run.dataset_size,
                run.dataset_format,
                json.dumps(run.db_config)
                if run.db_config is not None
                else pa.scalar(None, pa.string()),
                json.dumps(run.run_metadata)
                if run.run_metadata is not None
                else pa.scalar(None, pa.string()),
            )

            cur.execute(run_sql, params)
            run_id = cur.fetchone()[0]

            meas_sql = """
                INSERT INTO measurement (run_id, measurement_name, timestamp_utc, measured_values)
                VALUES ($1::UUID, $2, $3::TIMESTAMPTZ, ARRAY[ROW($4, $5), ROW($6, $7)]::measurement_value[])
            """

            for measurement in benchmark_input.measurements:
                params = (
                    run_id,
                    measurement.measurement_name,
                    measurement.timestamp,
                    measurement.values[0].value,
                    measurement.values[0].unit,
                    measurement.values[1].value,
                    measurement.values[1].unit,
                )
                cur.execute(meas_sql, params)

            conn.commit()
            return run_id


### CLI Commands


@click.group()
@click.version_option(version="1.0.0", prog_name="benchmark-result-cli")
def cli():
    """Benchmark Result Recording CLI"""
    pass


@cli.command()
def record():
    """Record benchmark results from JSON stdin."""
    db_uri = os.getenv("BENCHMARK_RESULT_DSN")
    if not db_uri:
        print(sys.stdin.read())
        return

    runner_id = os.getenv("BENCHMARK_RUNNER_ID")
    if not runner_id:
        raise click.ClickException(
            "BENCHMARK_RUNNER_ID environment variable is required"
        )

    try:
        input_json = json.load(sys.stdin)
    except json.JSONDecodeError as e:
        raise click.ClickException(f"Invalid JSON input: {e}")

    try:
        benchmark_input = BenchmarkInput(**input_json)
    except Exception as e:
        raise click.ClickException(f"Schema validation failed: {e}")

    run_id = record_benchmark(db_uri, benchmark_input, runner_id)
    driver_name = benchmark_input.benchmark_run.driver_name
    language = benchmark_input.benchmark_run.language
    click.echo(
        f"✓ Recorded benchmark results successfully (run_id={run_id}, driver={driver_name}, language={language})"
    )


@cli.command("register-runner")
def register_runner():
    """Register runner: check runner-env.sh file, create new runner if needed."""
    db_uri = os.getenv("BENCHMARK_RESULT_DSN")
    if not db_uri:
        raise click.ClickException(
            "BENCHMARK_RESULT_DSN environment variable is required"
        )

    existing_runner_id = read_runner_id_from_file()

    if existing_runner_id:
        # Check if runner exists in database
        if runner_exists_in_db(db_uri, existing_runner_id):
            return
        else:
            click.echo(
                f"⚠ Runner {existing_runner_id} not found in database, creating new runner..."
            )

    runner_info = capture_runner_info(db_uri)
    runner_id = create_runner(db_uri, runner_info)

    write_runner_id_to_file(runner_id)
    click.echo(f"✓ Created new runner: {runner_id}")


if __name__ == "__main__":
    cli()
