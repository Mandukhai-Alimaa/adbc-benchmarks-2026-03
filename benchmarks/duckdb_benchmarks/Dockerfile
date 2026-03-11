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

FROM --platform=linux/amd64 ghcr.io/astral-sh/uv:python3.13-bookworm-slim AS runtime

ARG DUCKDB_ODBC_DRIVER_VERSION

ENV DEBIAN_FRONTEND=noninteractive

# Install system dependencies and turbodbc build deps
RUN apt-get update && \
    apt-get install -y --no-install-recommends \
      build-essential \
      cmake \
      gnupg \
      libboost-dev \
      libboost-date-time-dev \
      libboost-locale-dev \
      odbcinst \
      pkg-config \
      unixodbc \
      unixodbc-dev \
      unzip \
      wget && \
    rm -rf /var/lib/apt/lists/*

# Build and install simdutf (required by turbodbc 5.x, not packaged in bookworm)
RUN wget -q https://github.com/simdutf/simdutf/archive/refs/tags/v5.2.0.tar.gz -O /tmp/simdutf.tar.gz && \
    tar -C /tmp -xzf /tmp/simdutf.tar.gz && \
    cmake -S /tmp/simdutf-5.2.0 -B /tmp/simdutf-build \
        -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
        -DSIMDUTF_TESTS=OFF \
        -DSIMDUTF_BENCHMARKS=OFF && \
    cmake --build /tmp/simdutf-build -j$(nproc) && \
    cmake --install /tmp/simdutf-build && \
    ldconfig && \
    rm -rf /tmp/simdutf*

# Install Arrow C++ development files (required by turbodbc 5.x)
RUN wget -q https://apache.jfrog.io/artifactory/arrow/debian/apache-arrow-apt-source-latest-bookworm.deb \
        -O /tmp/arrow-apt-source.deb && \
    dpkg -i /tmp/arrow-apt-source.deb && \
    rm /tmp/arrow-apt-source.deb && \
    apt-get update && \
    apt-get install -y --no-install-recommends libarrow-dev && \
    rm -rf /var/lib/apt/lists/*

# Install pybind11 headers system-wide (required by turbodbc 5.x meson build)
RUN uv pip install --system pybind11 && \
    PYBIND11_INCLUDE=$(python3 -c "import pybind11; print(pybind11.get_include())") && \
    cp -r "$PYBIND11_INCLUDE"/* /usr/local/include/

# Install dbc
RUN uv tool install dbc

# Install ADBC drivers (DuckDB for benchmarking, PostgreSQL for result recording)
RUN dbc install postgresql
RUN dbc install duckdb

# Install ODBC driver
RUN wget -O /tmp/duckdb-odbc.zip https://github.com/duckdb/duckdb-odbc/releases/download/v${DUCKDB_ODBC_DRIVER_VERSION}/duckdb_odbc-linux-amd64.zip && \
    unzip /tmp/duckdb-odbc.zip -d /opt/duckdb-odbc && \
    /opt/duckdb-odbc/unixodbc_setup.sh -s -D /opt/duckdb-odbc/libduckdb_odbc.so && \
    rm -rf /tmp/duckdb-odbc.zip

ENV DUCKDB_ODBC_DRIVER_NAME="DuckDB ODBC Driver"
ENV DUCKDB_ODBC_DRIVER_VERSION="${DUCKDB_ODBC_DRIVER_VERSION}"

WORKDIR /adbc-benchmarks

# Install Python dependencies from lockfile
COPY pyproject.toml uv.lock ./
RUN uv sync --group duckdb --no-dev

ENV PYTHONUNBUFFERED=1

CMD ["/bin/bash"]
