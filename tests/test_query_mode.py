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

import ast
import importlib.util
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import MagicMock, Mock

import pytest

from helpers import bigquery_helpers, duckdb_helpers

ROOT = Path(__file__).resolve().parents[1]
RUNNERS = [
    (database, path)
    for database in ("bigquery", "duckdb")
    for path in sorted(
        (ROOT / "benchmarks" / f"{database}_benchmarks/runners").glob("*.py")
    )
]


class MissingTable(Exception):
    pass


@pytest.fixture(autouse=True)
def query_environment(monkeypatch, tmp_path):
    monkeypatch.setenv("BENCHMARK_MODE", "query")
    monkeypatch.setenv("BENCHMARK_SCALE_FACTOR", "0.001")
    monkeypatch.setenv("BENCHMARK_ITERATIONS", "3")
    monkeypatch.setenv("BIGQUERY_PROJECT_ID", "test-project")
    monkeypatch.setenv("BIGQUERY_DATASET_ID", "tpch")
    monkeypatch.delenv("BIGQUERY_TABLE_NAME", raising=False)
    monkeypatch.setattr(bigquery_helpers, "QUERY_INPUT", tmp_path / "bigquery.json")
    monkeypatch.setattr(duckdb_helpers, "QUERY_INPUT", tmp_path / "duckdb.json")


def table_metadata():
    return SimpleNamespace(
        num_rows=6001215,
        schema=[
            SimpleNamespace(
                to_api_repr=lambda: {"name": "l_orderkey", "type": "INTEGER"}
            )
        ],
    )


@pytest.mark.parametrize("exists", [True, False])
@pytest.mark.parametrize("name", ["lineitem", "lineitem_sf1"])
def test_bigquery_reuses_existing_table_or_loads_once(exists, name, monkeypatch):
    monkeypatch.setenv("BIGQUERY_TABLE_NAME", name)
    client = Mock()
    client.get_table.side_effect = (
        [table_metadata()] if exists else [MissingTable(), table_metadata()]
    )
    generate, load = Mock(), Mock()
    bigquery_helpers.prepare_query_table(client, generate, load, MissingTable)
    target = bigquery_helpers.benchmark_input()
    assert target.table == f"test-project.tpch.{name}"
    assert target.file_path is None
    assert target.rows == 6001215
    assert target.metadata["table_reused"] == exists
    assert target.metadata["table_schema"][0]["name"] == "l_orderkey"
    assert generate.call_count == load.call_count == (0 if exists else 1)
    assert client.get_table.call_args.args == (f"test-project.tpch.{name}",)


def test_bigquery_permission_failure_never_loads():
    client = Mock()
    client.get_table.side_effect = PermissionError("denied")
    generate, load = Mock(), Mock()
    with pytest.raises(PermissionError, match="denied"):
        bigquery_helpers.prepare_query_table(client, generate, load, MissingTable)
    generate.assert_not_called()
    load.assert_not_called()
    assert not bigquery_helpers.QUERY_INPUT.exists()


def test_bigquery_missing_custom_table_loads_selected_name(monkeypatch, tmp_path):
    import pyarrow as pa
    import pyarrow.ipc as ipc

    monkeypatch.setenv("BIGQUERY_TABLE_NAME", "lineitem_sf1")
    monkeypatch.setattr(bigquery_helpers, "ROOT", tmp_path)
    path = bigquery_helpers.input_path()
    path.parent.mkdir(parents=True)
    table = pa.table({"l_orderkey": [1, 2]})
    with ipc.new_stream(path, table.schema) as writer:
        writer.write_table(table)
    connection, cursor = MagicMock(), MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    cursor.__enter__.return_value = cursor
    manager = ModuleType("adbc_driver_manager")
    backend = ModuleType("adbc_driver_manager.dbapi")
    backend.connect = Mock(return_value=connection)
    manager.dbapi = backend
    monkeypatch.setitem(sys.modules, "adbc_driver_manager", manager)
    monkeypatch.setitem(sys.modules, "adbc_driver_manager.dbapi", backend)
    bigquery_helpers.load_query_table()
    assert cursor.adbc_ingest.call_args.args[0] == "lineitem_sf1"
    assert cursor.adbc_ingest.call_args.kwargs == {"mode": "create"}


def load_module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize("mode", ["query", "all", "ingest"])
def test_duckdb_dbgen_and_real_python_runner(monkeypatch, tmp_path, capsys, mode):
    import duckdb
    import pyarrow.ipc as ipc

    path = tmp_path / "shared.duckdb"
    duckdb_helpers.prepare_query_database(path, "0.001")
    target = duckdb_helpers.benchmark_input()
    assert target.rows > 0
    expected_rows = target.rows
    with duckdb.connect(str(path), read_only=True) as connection:
        assert (
            connection.execute("SELECT COUNT(*) FROM lineitem").fetchone()[0]
            == target.rows
        )
        assert (
            dict(
                connection.execute("DESCRIBE lineitem").fetchall()[i][:2]
                for i in range(16)
            )["l_shipdate"]
            == "DATE"
        )
        if mode != "query":
            table = connection.execute(
                "SELECT * FROM lineitem LIMIT 3"
            ).fetch_arrow_table()
            expected_rows = table.num_rows
            input_file = tmp_path / "tpch-data/arrow/sf0.001/lineitem.arrows"
            input_file.parent.mkdir(parents=True)
            with ipc.new_stream(input_file, table.schema) as writer:
                writer.write_table(table)
            monkeypatch.setattr(duckdb_helpers, "ROOT", tmp_path)
    monkeypatch.setenv("BENCHMARK_MODE", mode)
    monkeypatch.setitem(sys.modules, "duckdb_helpers", duckdb_helpers)
    runner = load_module(
        ROOT / "benchmarks/duckdb_benchmarks/runners/duckdb-python.py",
        "real_duckdb_runner",
    )
    if mode == "query":
        monkeypatch.setattr(
            runner,
            "ingest_arrow_file",
            Mock(side_effect=AssertionError("must not ingest")),
        )
    monkeypatch.chdir(ROOT / "benchmarks/duckdb_benchmarks/runners")
    capsys.readouterr()
    runner.main()
    result = json.loads(capsys.readouterr().out)
    assert result["benchmark_run"]["dataset_size"] == expected_rows
    expected_names = []
    if mode in ("all", "ingest"):
        expected_names += ["ingest"] * 3
    if mode in ("all", "query"):
        expected_names += ["query"] * 3
    assert [
        measurement["measurement_name"] for measurement in result["measurements"]
    ] == expected_names
    assert all(
        measurement["values"][1]["value"] == expected_rows
        for measurement in result["measurements"]
    )


def prepared_input(database, tmp_path):
    if database == "bigquery":
        bigquery_helpers.QUERY_INPUT.write_text(
            json.dumps(
                {
                    "table": "test-project.tpch.lineitem_sf1",
                    "rows": 6001215,
                    "reused": True,
                    "schema": [],
                }
            )
        )
        return bigquery_helpers
    path = tmp_path / "prepared.duckdb"
    path.touch()
    duckdb_helpers.QUERY_INPUT.write_text(
        json.dumps(
            {
                "database": str(path),
                "scale": "0.001",
                "rows": 6001215,
                "schema": [],
                "engine_version": "v1.4.4",
            }
        )
    )
    return duckdb_helpers


@pytest.mark.parametrize(
    "database,path", RUNNERS, ids=[path.stem for _, path in RUNNERS]
)
@pytest.mark.parametrize("complete", [True, False])
def test_query_runners_never_ingest_and_fetch_every_row(
    database, path, complete, monkeypatch, tmp_path, capsys
):
    target_helpers = prepared_input(database, tmp_path)
    connection, cursor = MagicMock(), MagicMock()
    connection.__enter__.return_value = connection
    connection.cursor.return_value = cursor
    cursor.__enter__.return_value = cursor
    cursor.fetchone.return_value = ("test-version",)
    connection.execute.return_value.fetchone.return_value = ("test-version",)
    load = Mock(side_effect=AssertionError("query runners must not ingest"))
    query = Mock(return_value=(0.5, 6001215 if complete else 123))
    helpers = SimpleNamespace(
        query_all_rows=query,
        ingest_arrow_file=load,
        ingest_tbl_file=load,
        create_optimized_connection=Mock(return_value=connection),
        get_driver_info=lambda conn: {
            "driver_name": "test",
            "driver_version": "test",
            "db_name": database,
            "db_engine_version": "test",
        },
    )
    backend = SimpleNamespace(
        connect=Mock(return_value=connection), version="test", __version__="test"
    )
    namespace = {
        "os": os,
        "json": json,
        "Path": Path,
        "datetime": datetime,
        "timezone": timezone,
        "common_helpers": SimpleNamespace(get_git_sha=lambda: "test-sha"),
        f"{database}_helpers": target_helpers,
        "helpers": helpers,
        "dbapi": backend,
        "adbc_driver_manager": backend,
        "pyodbc": backend,
        "turbodbc": backend,
        "arrow_odbc": backend,
        "duckdb": backend,
        "sqlalchemy": backend,
        "get_version": lambda name: "test",
        "ingest_arrow_file": load,
        "ingest_and_count": load,
        "query_all_rows": query,
        "create_connection": lambda *args: connection,
        "open": Mock(
            side_effect=AssertionError("query runners must not recreate tables")
        ),
    }
    # Exercise each runner's control flow with database I/O replaced, without SDK imports.
    main = next(
        node
        for node in ast.parse(path.read_text()).body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    exec(
        compile(ast.Module(body=[main], type_ignores=[]), str(path), "exec"), namespace
    )
    if not complete:
        with pytest.raises(RuntimeError, match="Query returned 123 rows"):
            namespace["main"]()
    else:
        namespace["main"]()
        result = json.loads(capsys.readouterr().out)
        assert result["benchmark_run"]["dataset_size"] == 6001215
        assert [m["measurement_name"] for m in result["measurements"]] == ["query"] * 3
        assert query.call_count == 3
    load.assert_not_called()
    namespace["open"].assert_not_called()
    if database == "bigquery":
        assert "test-project.tpch.lineitem_sf1" in query.call_args.args[1]
    elif path.name == "adbc-duckdb.py":
        assert (
            backend.connect.call_args.kwargs["db_kwargs"]["access_mode"] == "read_only"
        )
    elif path.name == "duckdb-python.py":
        assert backend.connect.call_args.kwargs["read_only"] is True
    else:
        connect = (
            helpers.create_optimized_connection
            if path.name.startswith("turbodbc")
            else backend.connect
        )
        args = connect.call_args
        connection_string = args.kwargs.get("connection_string") or args.args[0]
        assert "access_mode=read_only" in connection_string
        assert str(tmp_path / "prepared.duckdb") in connection_string


@pytest.mark.parametrize("database", ["bigquery", "duckdb"])
@pytest.mark.parametrize("preparation_fails", [False, True])
def test_query_services_prepare_once_and_always_stop(
    database, preparation_fails, monkeypatch
):
    module = load_module(
        ROOT / f"benchmarks/{database}_benchmarks/conftest.py", f"{database}_fixture"
    )
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if "exec" in command and preparation_fails:
            raise RuntimeError("preparation failed")

    monkeypatch.setattr(module.subprocess, "run", run)
    fixture = getattr(module, f"{database}_services").__wrapped__()
    if preparation_fails:
        with pytest.raises(RuntimeError, match="preparation failed"):
            next(fixture)
    else:
        next(fixture)
        with pytest.raises(StopIteration):
            next(fixture)
    assert len(calls) == 3
    assert calls[0][:3] == ["docker", "compose", "up"]
    assert calls[1][-1] == f"/adbc-benchmarks/helpers/{database}_helpers.py"
    assert calls[2] == ["docker", "compose", "down"]


def test_query_mode_skips_host_input_generation(monkeypatch):
    module = load_module(ROOT / "conftest.py", "root_fixture")
    run = Mock(side_effect=AssertionError("query mode must not generate host input"))
    monkeypatch.setattr(module.subprocess, "run", run)
    request = SimpleNamespace(
        config=SimpleNamespace(getoption={"--mode": "query"}.__getitem__)
    )
    module.generate_data.__wrapped__(None, request)
    run.assert_not_called()
