# DataLens

DataLens is a local data analysis workbench for researchers and students. V0.3 adds preprocessing pipelines and version history to CSV import, paginated previews, descriptive statistics and read-only quality checks. A synthetic penguin dataset is available on first launch.

[简体中文](README_zh.md) · [Development rules](AGENTS.md) · [Product](docs/PRODUCT.md) · [Architecture and API](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md) · [Verification](docs/VERIFICATION.md) · [Changelog](CHANGELOG.md)

Inspect the local release with `git show --no-patch v0.3.0`.

## Run locally on Windows

Install 64-bit Python 3.12, Node.js 22.12 or later, and Git. Use two PowerShell windows. Run the commands in each window from the repository root.

**Window 1 · FastAPI**

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If `py` is unavailable, verify that `python --version` reports Python 3.12 and run `python -m venv .venv`. You can also use the full path to a Python 3.12 executable. The virtual environment commands above work without activation.

**Window 2 · Vue**

```powershell
Set-Location .\frontend
npm.cmd ci
npm.cmd run dev
```

Open `http://127.0.0.1:5173/` and select **上传 CSV** to load a file. The API health endpoint is `http://127.0.0.1:8000/api/health` and the OpenAPI documentation is at `http://127.0.0.1:8000/docs`. Check that both ports are free before startup. Press `Ctrl+C` in each window to stop the services.

To use another API port, set Uvicorn's `--port` in window 1 and set the same port in window 2 before starting Vite. For example, use `--port 8172` with `$env:DATALENS_API_PORT = '8172'`. Both the Vite dev server and preview server use this setting.

## Inspect data quality

Select a dataset and open **数据质量** in the sidebar. Try the [eight-row synthetic CSV](docs/examples/quality_example.csv) and compare the results with the [expected counts](docs/PRODUCT.md#合成数据示例).

| View | What to check |
| --- | --- |
| 质量概览 | Review dimensions, missing cells and rows, full-row duplicates, potential outlier cells and constant fields. The overview always uses 1.5 × IQR for all numeric fields. |
| 缺失值 | Sort and filter fields. Compare the bars with a heatmap of missing fractions in up to 50 consecutive blocks of rows. |
| 重复值 | Check all fields or a combination. Three matching rows count as three duplicate records and two redundant records if one is kept. |
| 异常值 | Choose a numeric field, IQR or Z-Score, and a threshold. Inspect the box plot and flagged values before drawing conclusions. |
| 字段质量 | Inspect the distinct fraction among nonmissing values, sample variance, standard deviation and low-variance flags. Adjust the variance threshold to match the units. |
| 时间序列 | Select an ISO date or timestamp, optional grouping field and fixed sampling interval. Check repeated times, off-grid observations and missing intervals per group. Times without offsets are treated as UTC. |

Open **方法与 Python** on any view for the method, formula, settings, use cases, limitations and example code. Run examples with the original CSV in the working directory or update the file path. The built-in CSV is in `backend/app/sample/`. DataLens leaves the original bytes intact and never deletes flagged records.

Numeric statistics use double precision. Columns that fail the precision check, including adjacent integers above the exact float range, use text statistics. Previews preserve original text. Duplicate checks compare trimmed text. Time continuity uses fixed intervals in seconds.

## Process and version data

Open **数据预处理**. Choose an operation and field, add steps in order and run **运行预览**. Compare the first ten rows on each side and the full-table counts. Select a step to edit its parameters, or use **撤销末步** to remove the last added step. Re-run the preview after edits.

The workbench supports missing values, deduplication, outlier flags, clipping and deletion, column management, type conversion, numeric, category and time filters, scaling and categorical encoding. **处理配置** saves a reusable sequence locally. **保存为派生数据集** creates a new dataset with its own CSV, parent, source, UTC timestamp, ordered parameters, changes and SHA-256 digests. Use **导出当前 CSV** to export the selected version. Back up the entire data directory, including SQLite and all CSVs.

Open **Python 处理脚本** after preview and download `process.py`. With the backend dependencies installed, run `python process.py input.csv output.csv` using the exact parent CSV and a new output path. The script verifies both hashes. Explicit type annotations are stored in DataLens metadata because CSV has no schema.

Statistical transformations fit the current table. Split data before predictive studies and fit only on training observations. Backward filling and interpolation use future rows. Process one ordered, equally spaced series at a time for interpolation.

## CSV format and storage

Use a comma-separated UTF-8 file with an optional BOM. Include a header with unique, nonempty names and at least one data row. Limits are 10 MiB (10,485,760 bytes), 100,000 rows, 128 columns, and 500,000 data cells. Export from Excel using its **CSV UTF-8 (Comma delimited)** format.

The backend stores unchanged upload bytes in `backend/data/uploads/` and metadata and statistics in `backend/data/datasets.sqlite3`. To choose a different location, set `$env:DATALENS_DATA_DIR` to an absolute path outside the repository before launching the backend. Back up both the database and the uploads directory together while the backend is stopped.

V0.3 runs as a single-user, loopback-only application. See the [architecture document](docs/ARCHITECTURE.md) for parsing rules, statistical definitions, API examples and capacity limits. Run `.\.venv\Scripts\python.exe benchmark.py` in `backend/` on Windows to reproduce the bounded 420,000-row experiment in temporary storage.

## Tests and build

Run the backend tests from `backend/`.

```powershell
.\.venv\Scripts\python.exe -m pytest
```

Run the frontend tests and production build from `frontend/`.

```powershell
npm.cmd test
npm.cmd run build
```

To try the built frontend with the local backend running, run `npm.cmd run preview` and open `http://127.0.0.1:4173/`.

See the [verification record](docs/VERIFICATION.md) for test commands, synthetic-data checks, browser coverage and dependency audits. Before committing, review staged files for uploads, databases, credentials and local artifacts alongside the [ignore rules](.gitignore).
