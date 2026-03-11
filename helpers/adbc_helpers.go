// Copyright 2025 Columnar Technologies Inc.
//
// Licensed under the Apache License, Version 2.0 (the "License");
// you may not use this file except in compliance with the License.
// You may obtain a copy of the License at
//
//     http://www.apache.org/licenses/LICENSE-2.0
//
// Unless required by applicable law or agreed to in writing, software
// distributed under the License is distributed on an "AS IS" BASIS,
// WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
// See the License for the specific language governing permissions and
// limitations under the License.

package helpers

import (
	"context"
	"errors"
	"fmt"
	"os"
	"runtime"
	"time"

	"github.com/apache/arrow-adbc/go/adbc"
	"github.com/apache/arrow-go/v18/arrow/array"
	"github.com/apache/arrow-go/v18/arrow/ipc"
)

func openArrowReader(path string) (array.RecordReader, error) {
	f, err := os.Open(path)
	if err != nil {
		return nil, fmt.Errorf("opening %s: %w", path, err)
	}

	r, err := ipc.NewReader(f)
	if err != nil {
		f.Close()
		return nil, fmt.Errorf("ipc.NewReader failed: %w", err)
	}

	runtime.AddCleanup(r, func(c *os.File) {
		if err := c.Close(); err != nil {
			fmt.Fprintln(os.Stderr, "file close error: ", err)
		}
	}, f)

	return r, nil
}

// IngestArrowFile ingests a single arrow file into the specified table
// Returns the duration of the ingestion operation and the number of rows ingested
func IngestArrowFile(ctx context.Context, conn adbc.Connection, filePath string, tableName string) (time.Duration, int64, error) {
	reader, err := openArrowReader(filePath)
	if err != nil {
		return -1, -1, fmt.Errorf("could not open Arrow reader for %s: %w", filePath, err)
	}
	defer reader.Release()

	start := time.Now()

	rowsIngested, err := adbc.IngestStream(ctx, conn, reader, tableName, adbc.OptionValueIngestModeReplace, adbc.IngestStreamOptions{})
	if err != nil {
		return -1, -1, fmt.Errorf("IngestStream failed for %s: %w", filePath, err)
	}

	return time.Since(start), rowsIngested, nil
}

// QueryAllRows queries all rows from a table and returns the duration and row count
func QueryAllRows(ctx context.Context, conn adbc.Connection, tableName string) (duration time.Duration, rowCount int64, err error) {
	stmt, err := conn.NewStatement()
	if err != nil {
		return -1, -1, fmt.Errorf("NewStatement failed: %w", err)
	}
	defer func() {
		err = errors.Join(err, stmt.Close())
	}()

	if err := stmt.SetSqlQuery(fmt.Sprintf("SELECT * FROM %s;", tableName)); err != nil {
		return -1, -1, fmt.Errorf("SetSqlQuery failed: %w", err)
	}

	start := time.Now()

	result, _, err := stmt.ExecuteQuery(ctx)
	if err != nil {
		return -1, -1, fmt.Errorf("ExecuteQuery failed: %w", err)
	}
	defer result.Release()

	totalRowsRead := int64(0)
	for result.Next() {
		recordBatch := result.RecordBatch()
		totalRowsRead += recordBatch.NumRows()
	}

	if err := result.Err(); err != nil {
		return -1, -1, fmt.Errorf("failed during result iteration: %w", err)
	}

	return time.Since(start), totalRowsRead, nil
}

func GetEnvOrDefault(key, defaultValue string) string {
	if value := os.Getenv(key); value != "" {
		return value
	}
	return defaultValue
}
