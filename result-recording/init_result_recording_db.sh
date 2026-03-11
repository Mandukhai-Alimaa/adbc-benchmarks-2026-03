#!/bin/bash

# Copyright 2025 Columnar Technologies Inc.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#      http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

set -euo pipefail

echo "Setting up benchmark result recording database..."

# Change to the result-recording directory
cd "$(dirname "$0")"

docker compose -f db-setup/compose.yaml up benchmark-postgres --wait
docker compose -f db-setup/compose.yaml exec -T benchmark-postgres psql -U benchmark -d benchmark-result < db-setup/init-schema.sql

docker compose -f db-setup/compose.yaml exec -T benchmark-postgres psql -U benchmark -d benchmark-result -c "\dt"

echo "Benchmark result recording database is ready!"
