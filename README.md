# DataLens

[![GitHub Actions CI](https://github.com/zyx-ux/DataLens/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/zyx-ux/DataLens/actions/workflows/ci.yml)
[![MIT license](https://img.shields.io/badge/license-MIT-315c48)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#run-locally-on-windows)
[![Vue 3](https://img.shields.io/badge/Vue-3-2e7860?logo=vuedotjs&logoColor=white)](#architecture-and-repository-layout)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-007f70?logo=fastapi&logoColor=white)](docs/ARCHITECTURE.md)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-1868a6?logo=docker&logoColor=white)](#run-with-docker)

**A local CSV workbench for research and teaching.** Inspect data quality, preview preprocessing steps, and save derived datasets with a record of each transformation. Reproduce the result with a downloadable Python script while preserving the original CSV. The interface uses Simplified Chinese.

[简体中文](README_zh.md) · [Quick start](#quick-start) · [Data quality](#inspect-data-quality) · [Preprocessing](#process-and-version-data) · [Docker](#run-with-docker) · [Tests](#tests-and-build)

![DataLens showing the built-in synthetic penguin sample](docs/screenshots/workbench.jpg)

| Workspace | What you can do in V0.3 |
| --- | --- |
| Preview and statistics | Page through original text, check inferred types, distributions and missing values. |
| Data quality | Investigate duplicates, potential outliers, field variation and gaps by group. |
| Preprocessing | Compare before and after, reuse recipes and trace each version to its parent with SHA-256 digests. |

DataLens is available under the [MIT License](LICENSE). Third-party materials retain their own license terms. See [Third-party notices](THIRD_PARTY_NOTICES.md) for the icons used in the documentation screenshots.

## Quick start

On Windows, install 64-bit Python 3.12, Node.js 24 with npm and Git. Clone the repository using the URL under **Code**, open PowerShell in the checkout and run

```powershell
.\scripts\start-windows.cmd
```

The launcher checks the ports, prepares `backend/.venv`, installs locked Python packages and runs `npm ci` if Vite is missing. The first run needs access to the package registries. After API startup, open `http://127.0.0.1:5173/`. Press `Ctrl+C` in the launcher window to stop both processes. After a frontend lock change, run `npm.cmd ci` in `frontend/` before restarting.

If Python is outside `PATH`, set `$env:DATALENS_PYTHON` to its full executable path before the first run. For a manual installation use the steps below.

## Run locally on Windows

Check `py -3.12 --version`, `node --version`, `npm.cmd --version` and `git --version`. Use two PowerShell windows, each starting in the repository root.

**Window 1 · FastAPI**

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

If `py` is unavailable, verify that `python --version` reports Python 3.12 and run `python -m venv .venv`. You can also use the full path to a Python 3.12 executable. The virtual environment commands above work without activation.

**Window 2 · Vue**

```powershell
Set-Location .\frontend
npm.cmd ci
npm.cmd run dev
```

Open `http://127.0.0.1:5173/` and select **Upload CSV (上传 CSV)** to load a file. The API health endpoint is `http://127.0.0.1:8000/api/health` and the OpenAPI documentation is at `http://127.0.0.1:8000/docs`. Check that both ports are free before startup. Press `Ctrl+C` in each window to stop the services.

To use another API port, set Uvicorn's `--port` in window 1 and set the same port in window 2 before starting Vite. For example, use `--port 8172` with `$env:DATALENS_API_PORT = '8172'`. Both the Vite dev server and preview server use this setting.

## Inspect data quality

Select a dataset and open **Data Quality (数据质量)** in the sidebar. Try the [eight-row synthetic CSV](docs/examples/quality_example.csv) and compare the results with the [expected counts](docs/PRODUCT.md#合成数据示例).

![Quality overview with one missing cell and two duplicate rows](docs/screenshots/quality-overview.jpg)

| View | What to check |
| --- | --- |
| Overview (质量概览) | Review dimensions, missing cells and rows, full-row duplicates, potential outlier cells and constant fields. The overview always uses 1.5 × IQR for all numeric fields. |
| Missing Values (缺失值) | Sort and filter fields. Compare the bars with a heatmap of missing fractions in up to 50 consecutive blocks of rows. |
| Duplicates (重复值) | Check all fields or a combination. Three matching rows count as three duplicate records and two redundant records if one is kept. |
| Outliers (异常值) | Choose a numeric field, IQR or Z-Score, and a threshold. Inspect the box plot and flagged values before drawing conclusions. |
| Field Quality (字段质量) | Inspect the distinct fraction among nonmissing values, sample variance, standard deviation and low-variance flags. Adjust the variance threshold to match the units. |
| Time Series (时间序列) | Select an ISO date or timestamp, optional grouping field and fixed sampling interval. Check repeated times, off-grid observations and missing intervals per group. Times without offsets are treated as UTC. |

Open **Method & Python (方法与 Python)** on any view for the method, formula, settings, use cases, limitations and example code. Run examples with the original CSV in the working directory or update the file path. The built-in CSV is in `backend/app/sample/`. DataLens leaves the original bytes intact and never deletes flagged records.

Numeric statistics use double precision. Columns that fail the precision check, including adjacent integers above the exact float range, use text statistics. Previews preserve original text. Duplicate checks compare trimmed text. Time continuity uses fixed intervals in seconds.

## Process and version data

![DataLens workflow using synthetic data. Upload a CSV, inspect quality, fill missing values, deduplicate rows, compare the preview, and download a Python script.](docs/screenshots/workflow.gif)

Try this with `quality_example.csv`. Under **Preprocessing (数据预处理)**, select **Median Fill (中位数填充)** for `value` to fill the missing value with 10. Choose **Add Step (添加步骤)**, select **Deduplicate (重复值处理)** and leave all fields unchecked for full-row deduplication. Select **Run Preview (运行预览)**. The result has 7 rows, 4 columns and no missing cells. The original keeps all 8 rows.

![Median fill followed by full-row deduplication](docs/screenshots/processing.jpg)

Choose an operation and field, add steps in order and run the preview. Compare the first ten rows on each side and the full-table counts. Select a step to edit its parameters, or use **Undo Last Step (撤销末步)** to remove the last added step. Re-run the preview after edits.

The workbench supports missing values, deduplication, outlier flags, clipping and deletion, column management, type conversion, numeric, category and time filters, scaling and categorical encoding. **Processing Recipes (处理配置)** saves a reusable sequence locally. **Save as Derived Dataset (保存为派生数据集)** creates a new dataset with its own CSV, parent, source, UTC timestamp, ordered parameters, changes and SHA-256 digests. Use **Export Current CSV (导出当前 CSV)** to export the selected version. Back up the entire data directory, including SQLite and all CSVs.

Open **Python Processing Script (Python 处理脚本)** after preview and select **Download process.py (下载 process.py)**. With the backend dependencies installed, run `python process.py input.csv output.csv` using the exact parent CSV and a new output path. The script verifies both hashes. Characters that the output terminal or pipe cannot encode appear as escapes such as `\u6c49` in the printed summary. The CSV itself is written in UTF-8. Explicit type annotations are stored in DataLens metadata because CSV has no schema.

Statistical transformations fit the current table. Split data before predictive studies and fit only on training observations. Backward filling and interpolation use future rows. Separate groups, sort each by time and verify equal spacing before interpolating. In the example, row 4 belongs to A but the next value belongs to B. Row-based interpolation returns 10.5 across stations. Use the median example above for the walkthrough.

## CSV format and storage

Use a comma-separated UTF-8 file with an optional BOM, unique nonempty headers and at least one data row. The default import ceilings are **200 MiB, 1,000,000 data rows, 500 columns and 20,000,000 data cells**. All four apply. For example, 500 columns allow up to 40,000 rows. Export from Excel using **CSV UTF-8 (Comma delimited)**.

The upload dialog shows file transfer progress, then reports that the server is validating and calculating full-dataset statistics. Browsing uses server-side pages. Preprocessing has a separate default budget of **64 MiB and 10,000,000 cells** because transformations keep the working table in memory. You can still browse, run quality checks and export datasets above that budget. See [capacity settings](docs/ARCHITECTURE.md#容量配置).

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

## Architecture and repository layout

The Vue 3, TypeScript and Vite frontend uses Element Plus and ECharts. FastAPI
routes requests to CSV parsing, Pandas and NumPy statistics, preprocessing, script
generation, and the SQLite-backed store. The default boundary is one local
user on loopback; Docker adds a local Nginx frontend but does not add
authentication.

```text
backend/app/       FastAPI routes, CSV/statistics, quality, processing, store
backend/tests/     Backend unit and API tests
frontend/src/      Vue views, shared API types, quality and processing panels
docs/              Product, architecture/API, verification, examples, previews
.github/           CI, issue forms, pull request template
docker/            Backend image, frontend image, and Nginx proxy
scripts/           Windows one-click launcher
```

## Run with Docker

Run `docker compose config` and `docker compose up --build`, then open
`http://127.0.0.1:8080/`. The named Docker volume stores the SQLite database
and CSV files. `docker compose down` stops the services and retains the volume.

Compose passes through the capacity settings. Its Nginx proxy caps requests at 200 MiB. For large files, leave room on the data volume for the original, any derived exports and temporary analysis files. See [capacity settings](docs/ARCHITECTURE.md#容量配置).

## Roadmap, contribution, and limitations

V0.1 covers the CSV workbench, V0.2 quality analysis, and V0.3 preprocessing
and version history. V0.4 exploratory visualization and later scientific
analysis stages remain planned and are not implemented in this release. See
[`docs/ROADMAP.md`](docs/ROADMAP.md). The [release candidate notes](docs/RELEASE_NOTES_0.3.1.md)
cover the first public release preparation.

[Product scope](docs/PRODUCT.md) · [Development progress](docs/PROGRESS.md) · [Changelog](CHANGELOG.md)

Please read [`CONTRIBUTING.md`](CONTRIBUTING.md) before opening a pull request
and [`SECURITY.md`](SECURITY.md) before reporting a vulnerability. Key V0.3
limitations include single-user loopback operation, a separate memory budget for
preprocessing, fixed-second time intervals, and the
fact that preprocessing interpolation follows current row order without
automatic time sorting or group inference. See the architecture and progress
documents for the full statistical definitions and known limits.
