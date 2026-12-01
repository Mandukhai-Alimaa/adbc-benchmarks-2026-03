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

FROM --platform=linux/amd64 ghcr.io/astral-sh/uv:python3.13-bookworm AS runtime

ARG BIGQUERY_ODBC_DRIVER_VERSION

ENV DEBIAN_FRONTEND=noninteractive

# Install system dependencies
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    wget \
    gnupg \
    lsb-release \
    && rm -rf /var/lib/apt/lists/*

# Install Google Cloud SDK
RUN echo "deb [signed-by=/usr/share/keyrings/cloud.google.gpg] https://packages.cloud.google.com/apt cloud-sdk main" | \
    tee -a /etc/apt/sources.list.d/google-cloud-sdk.list && \
    curl https://packages.cloud.google.com/apt/doc/apt-key.gpg | \
    gpg --dearmor -o /usr/share/keyrings/cloud.google.gpg && \
    apt-get update && \
    apt-get install -y \
      build-essential \
      cmake \
      google-cloud-cli \
      libboost-dev \
      libboost-date-time-dev \
      libboost-locale-dev \
      pkg-config \
      unixodbc \
      unixodbc-dev && \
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

# Install Go compiler for Go runners
RUN wget -q "https://go.dev/dl/go1.25.5.linux-amd64.tar.gz" && \
    tar -C /usr/local -xzf "go1.25.5.linux-amd64.tar.gz" && \
    rm "go1.25.5.linux-amd64.tar.gz"

# Install dbc and drivers
RUN uv tool install dbc
RUN dbc install postgresql
RUN dbc install bigquery

# Only needed when query mode must prepare a missing lineitem table.
RUN uv pip install --system tpchgen-cli==4.0.0

RUN wget -O /tmp/bigquery-odbc.tgz https://storage.googleapis.com/simba-bq-release/odbc/SimbaODBCDriverforGoogleBigQuery_${BIGQUERY_ODBC_DRIVER_VERSION}-Linux.tar.gz && \
    mkdir -p /opt/bigquery-odbc /tmp/bigquery-odbc && \
    tar --strip-components 1 -C /tmp/bigquery-odbc -xvf /tmp/bigquery-odbc.tgz && \
    tar --strip-components 1 -C /opt/bigquery-odbc -xvf /tmp/bigquery-odbc/SimbaODBCDriverforGoogleBigQuery64_${BIGQUERY_ODBC_DRIVER_VERSION}.tar.gz && \
    cp -r /tmp/bigquery-odbc/Tools/ /opt/bigquery-odbc/ && \
    cp /tmp/bigquery-odbc/GoogleBigQueryODBC.did /opt/bigquery-odbc/lib/ && \
    cp -r /opt/bigquery-odbc/ErrorMessages/en-US/ /opt/bigquery-odbc/lib/ && \
    rm -rf /tmp/bigquery-odbc && \
    rm /tmp/bigquery-odbc.tgz

ENV BIGQUERY_ODBC_DRIVER_NAME="Simba ODBC Driver for Google BigQuery"
ENV BIGQUERY_ODBC_DRIVER_VERSION="${BIGQUERY_ODBC_DRIVER_VERSION}"

COPY <<EOF /etc/odbc.ini
[ODBC Data Sources]
Google BigQuery 64-bit=Simba ODBC Driver for Google BigQuery 64-bit
[Google BigQuery 64-bit]
Description=Simba ODBC Driver for Google BigQuery (64-bit) DSN
Driver=/opt/bigquery-odbc/lib/libgooglebigqueryodbc_sb64.so
SQLDialect=1
OAuthMechanism=3
AllowLargeResults=1
LargeResultsDataSetId=_bqodbc_temp_tables
EnableHTAPI=1
HTAPI_MinResultsSize=1000
HTAPI_MinActivationRatio=3
EOF

WORKDIR /adbc-benchmarks

# Install Python dependencies from lockfile
COPY pyproject.toml uv.lock ./
RUN uv sync --group bigquery --no-dev

ENV PATH="/usr/local/go/bin:${PATH}"
ENV PYTHONUNBUFFERED=1

CMD ["/bin/bash"]
