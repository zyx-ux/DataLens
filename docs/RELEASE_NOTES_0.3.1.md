# DataLens v0.3.1 · 首次公开发布候选

[English](#english)

DataLens 是面向科研与教学的本地单用户 CSV 工作台。它提供原始数据预览、描述统计、质量检查、预处理流水线和派生版本历史，可下载独立 Python 脚本复现处理结果。

## 功能与修复

- 质量检查覆盖缺失、重复、潜在异常、字段变异性和固定间隔的时间序列。
- 预处理支持填补、去重、异常标记、筛选、类型转换、缩放和分类编码。保存时保留父版本、处理步骤与 SHA-256。
- 修复独立脚本在 Windows cp1252 等编码环境中打印含中文的摘要会异常退出的问题。可表示的字符直接显示，其余字符转义。CSV 继续以 UTF-8 写入，处理结果和精度保持一致。
- 改善双语 README 导航与操作说明，加入[合成样本演示](screenshots/workflow.gif)。容器 CI 检查 Nginx 的 200 MiB 上传边界、重建容器后的原件和派生文件及其处理历史，以及独立 Python 脚本重放结果。

## 安装与试用

- Windows 安装 Python 3.12、Node.js 24 与 Git，从项目根目录运行 `scripts\start-windows.cmd`，打开 `http://127.0.0.1:5173/`。
- Docker Compose 环境运行 `docker compose up --build`，打开 `http://127.0.0.1:8080/`。命名卷保存 SQLite 与 CSV。
- 上传[八行合成样本](examples/quality_example.csv)，用中位数填充 `value`，再整行去重。预览应显示 8 → 7 行、1 → 0 个缺失单元格。保存派生版本并下载脚本。详见[中文 README](../README_zh.md)。

## 已知限制

应用供可信的本地单用户使用，无登录功能。默认导入限制为 200 MiB、100 万行、500 列和 2,000 万数据单元格。内存预处理另限 64 MiB 与 1,000 万单元格。时间连续性按固定秒数检查，方向填补和插值依据当前行序，需先检查分组、排序及未来信息泄漏。预测分析应先划分数据，仅在训练集拟合参数。

项目采用 [MIT 许可证](../LICENSE)。第三方资源沿用各自的[许可](../THIRD_PARTY_NOTICES.md)。正式发布前按[发布手册](RELEASE.md)核对候选提交和验证结果。

## English

DataLens is a local, single-user CSV workbench for research and teaching. It combines dataset preview, descriptive statistics, quality checks, preprocessing pipelines, and version history. Download a standalone Python script to reproduce a derived dataset.

### Features and fixes

- Check missing values, duplicates, potential outliers, field variation, and fixed-interval time series.
- Preview filling, deduplication, outlier flags, filtering, type conversion, scaling, and categorical encoding. Saved versions retain their parent, steps, and SHA-256 digests.
- Standalone scripts now escape characters that a terminal or pipe cannot encode, including Chinese text under Windows cp1252. CSV output remains UTF-8 with the same values and numerical precision.
- Updated bilingual README navigation and UI guidance with a [synthetic-data demo](screenshots/workflow.gif). Container CI checks the 200 MiB Nginx upload boundary, file and processing history persistence after container recreation, and standalone Python replay.

### Install and try

- On Windows, install Python 3.12, Node.js 24, and Git. Run `scripts\start-windows.cmd` from the project root and open `http://127.0.0.1:5173/`.
- With Docker Compose, run `docker compose up --build` and open `http://127.0.0.1:8080/`. SQLite and CSV files live in a named volume.
- Upload the [eight-row synthetic CSV](examples/quality_example.csv), fill `value` with its median, and deduplicate whole rows. The preview shows 8 → 7 rows and 1 → 0 missing cells. Save the derived version and download the script. See the [English README](../README.md) for details.

### Known limitations

Run DataLens on loopback for one trusted user. It has no login. Default import limits are 200 MiB, 1,000,000 rows, 500 columns, and 20,000,000 data cells. In-memory preprocessing has a separate default budget of 64 MiB and 10,000,000 cells. Time continuity uses fixed-second intervals. Directional filling and interpolation follow the current row order. Check group boundaries, time order, and future-data leakage. Fit predictive transformations on training observations only.

DataLens uses the [MIT License](../LICENSE). Third-party materials retain their [own terms](../THIRD_PARTY_NOTICES.md). The [release guide](RELEASE.md) describes verification before public distribution.
