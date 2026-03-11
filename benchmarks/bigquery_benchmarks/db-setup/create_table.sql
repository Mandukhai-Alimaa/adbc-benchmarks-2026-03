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

DROP TABLE IF EXISTS lineitem;

CREATE TABLE lineitem (
    l_orderkey     INT64,
    l_partkey      INT64,
    l_suppkey      INT64,
    l_linenumber   INT64,
    l_quantity     FLOAT64,
    l_extendedprice FLOAT64,
    l_discount     FLOAT64,
    l_tax          FLOAT64,
    l_returnflag   STRING,
    l_linestatus   STRING,
    l_shipdate     STRING,
    l_commitdate   STRING,
    l_receiptdate  STRING,
    l_shipinstruct STRING,
    l_shipmode     STRING,
    l_comment      STRING
);
