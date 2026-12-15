# DataLens

DataLens is a local data analysis workbench for researchers and students. The validated V0.2 baseline adds read-only data quality analysis to the CSV uploader, paginated preview, automatic field typing, descriptive statistics, and missing-value chart. A synthetic penguin dataset is available on first launch.

[简体中文](README_zh.md) · [Development rules](AGENTS.md) · [Product](docs/PRODUCT.md) · [Architecture and API](docs/ARCHITECTURE.md) · [Roadmap](docs/ROADMAP.md) · [Progress](docs/PROGRESS.md) · [Verification](docs/VERIFICATION.md) · [Changelog](CHANGELOG.md)

The local release reference is `v0.2.0`. To inspect the annotated tag and its commit, run `git show --no-patch v0.2.0`.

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

Each indicator has its own definition. Pandas may convert integers outside the 64-bit range to floating point, which can merge adjacent values and affect distinct counts and constant-field flags. Previews preserve the original text. Duplicate checks compare trimmed text. Time continuity uses fixed intervals in seconds, so calendar months, business days and daylight-saving adjustments fall outside its scope.

## CSV format and storage

Use a comma-separated UTF-8 file with an optional BOM. Include a header with unique, nonempty names and at least one data row. Limits are 10 MiB (10,485,760 bytes), 100,000 rows, 128 columns, and 500,000 data cells. Export from Excel using its **CSV UTF-8 (Comma delimited)** format.

The backend stores unchanged upload bytes in `backend/data/uploads/` and metadata and statistics in `backend/data/datasets.sqlite3`. To choose a different location, set `$env:DATALENS_DATA_DIR` to an absolute path outside the repository before launching the backend. Back up both the database and the uploads directory together while the backend is stopped.

V0.2 runs as a single-user, loopback-only application. See the [architecture document](docs/ARCHITECTURE.md) for parsing rules, statistical definitions, API examples and capacity limits.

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
