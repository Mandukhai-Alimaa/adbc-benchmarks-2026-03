-- Copyright 2025 Columnar Technologies Inc.
--
-- Licensed under the Apache License, Version 2.0 (the "License");
-- you may not use this file except in compliance with the License.
-- You may obtain a copy of the License at
--
--     http://www.apache.org/licenses/LICENSE-2.0
--
-- Unless required by applicable law or agreed to in writing, software
-- distributed under the License is distributed on an "AS IS" BASIS,
-- WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
-- See the License for the specific language governing permissions and
-- limitations under the License.

-- Custom type for measurements
CREATE TYPE measurement_value AS (
    value DOUBLE PRECISION,
    unit TEXT
);

-- Runner table - corresponds to a machine
CREATE TABLE runner (
    runner_id UUID PRIMARY KEY DEFAULT gen_random_uuid(), -- supabase dont support uuidv7()
    os TEXT NOT NULL,
    cpu_cores INTEGER NOT NULL,
    total_mem_bytes BIGINT NOT NULL,
    cpu_model TEXT,
    disk_type TEXT,
    disk_total_bytes BIGINT,
    network_mbps REAL,
    network_latency_ms REAL,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Benchmark run table
CREATE TABLE benchmark_run (
    run_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    runner_id UUID NOT NULL REFERENCES runner(runner_id),
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    run_type TEXT NOT NULL,           -- e.g. 'ci', 'local'
    language TEXT NOT NULL,           -- e.g. 'python', 'go'
    driver_name TEXT NOT NULL,        -- e.g. 'Simba ODBC Driver for Google BigQuery', 'ADBC Driver Foundry Driver for Trino'
    driver_version TEXT NOT NULL,     -- driver version (3.1.6.1026, v0.3.0)
    driver_manager_name TEXT,         -- driver manager name (e.g. 'turbodbc', 'arrow-odbd')
    driver_manager_version TEXT,      -- connector lib version (turbodbc.__version__, adbc driver manager)
    db_name TEXT NOT NULL,            -- e.g. 'postgres'
    db_engine_version TEXT NOT NULL,  -- result of SELECT version()
    db_config JSONB,                     -- db specific settings
    dataset_name TEXT NOT NULL,       -- e.g. 'tpch_lineitem_sf=10000'
    dataset_size BIGINT,                 -- number of rows or bytes
    dataset_format TEXT NOT NULL,    -- format of the ingested data, arrow or tbl?
    run_metadata JSONB                   -- runtime metadata (e.g., {"git_sha": "abc123..."})
);

-- Measurement table
CREATE TABLE measurement (
    meas_id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    run_id UUID NOT NULL REFERENCES benchmark_run(run_id),
    timestamp_utc TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    measurement_name TEXT NOT NULL,   -- e.g., 'ingest', 'query'
    measured_values measurement_value[] NOT NULL
);
