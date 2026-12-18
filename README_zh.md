# DataLens

[![GitHub Actions CI](https://github.com/zyx-ux/DataLens/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/zyx-ux/DataLens/actions/workflows/ci.yml)
[![MIT 许可证](https://img.shields.io/badge/license-MIT-315c48)](LICENSE)
[![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](#在-windows-本地运行)
[![Vue 3](https://img.shields.io/badge/Vue-3-2e7860?logo=vuedotjs&logoColor=white)](#技术架构与项目目录)
[![FastAPI](https://img.shields.io/badge/FastAPI-backend-007f70?logo=fastapi&logoColor=white)](docs/ARCHITECTURE.md)
[![Docker Compose](https://img.shields.io/badge/Docker-Compose-1868a6?logo=docker&logoColor=white)](#使用-docker-运行)

**面向科研与教学的本地 CSV 数据分析工作台。** 检查数据质量、预览预处理步骤、保存带操作记录的派生数据集。原始文件保留，可下载独立 Python 脚本复现结果。

[English](README.md) · [快速开始](#快速开始) · [数据质量](#检查数据质量) · [预处理](#预处理与版本复现) · [Docker](#使用-docker-运行) · [测试](#测试与构建)

![工作台显示内置合成企鹅数据](docs/screenshots/workbench.jpg)

| 工作区 | V0.3 当前功能 |
| --- | --- |
| 预览与统计 | 分页核对原始单元格文本、字段类型、描述统计和缺失分布。 |
| 数据质量 | 只读检查重复、潜在异常、字段变异性和分组时间断点。 |
| 数据预处理 | 对照处理前后结果，复用配置，通过父版本和 SHA-256 追溯来源。 |

DataLens 采用 [MIT 许可证](LICENSE)。第三方资源沿用各自的许可条款。文档截图所用图标见[第三方版权声明](THIRD_PARTY_NOTICES.md)。

## 快速开始

Windows 安装 64 位 Python 3.12、Node.js 24（含 npm）和 Git。从仓库的 **Code** 复制地址，用 `git clone` 克隆到本机，在仓库根目录打开 PowerShell 运行

```powershell
.\scripts\start-windows.cmd
```

脚本检查端口、准备 `backend/.venv`、安装锁定的 Python 依赖，并在缺少 Vite 时执行 `npm ci`。首次安装需联网。后端启动后打开 `http://127.0.0.1:5173/`。在启动窗口按 `Ctrl+C` 停止两项服务。前端锁文件变更后，请在 `frontend/` 手动执行 `npm.cmd ci` 再启动。

若 Python 位于 `PATH` 外，首次启动前把 `$env:DATALENS_PYTHON` 设为 Python 3.12 可执行文件的完整路径。也可以按下列步骤手动安装。

## 在 Windows 本地运行

1. 安装 64 位 Python 3.12、Node.js 22.12 或更新版本以及 Git。安装后重新打开 PowerShell，使用 `py -3.12 --version`、`node --version`、`npm.cmd --version` 和 `git --version` 确认命令可用。
2. 在仓库根目录打开两个 PowerShell 窗口。

### 窗口一 · 后端

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

没有 `py` 时，用 `python --version` 确认版本为 3.12，再执行 `python -m venv .venv`。如果 `python` 打开 Microsoft Store，请用已安装的 Python 3.12 可执行文件绝对路径执行 `-m venv .venv`。仅运行产品时，也可用 `-r requirements.txt -c requirements-lock.txt` 安装运行依赖。

### 窗口二 · 前端

```powershell
Set-Location .\frontend
npm.cmd ci
npm.cmd run dev
```

浏览器打开 `http://127.0.0.1:5173/`。后端健康检查为 `http://127.0.0.1:8000/api/health`，返回 `{"status":"ok"}`。交互式 API 文档为 `http://127.0.0.1:8000/docs`。使用 `Ctrl+C` 停止各窗口的服务。

## 使用工作台

1. 点击 **上传 CSV**，选择或拖入文件，再点击 **上传文件**。使用 UTF-8 或 UTF-8 BOM 编码、逗号分隔，第一行写唯一且非空的列名。使用 Excel 时可选择 **CSV UTF-8（逗号分隔）**。
2. 在 **数据预览** 查看原始单元格文本，使用表格底部控件翻页或调整每页行数。工作台同时显示行数、列数、缺失数、缺失率、文件大小及自动推断的类型。
3. 在 **描述性统计** 查看数值字段的均值、样本标准差和分位数，以及其他字段的最高频值。可从左侧栏切换已有数据集。

默认导入上限为 **200 MiB、100 万数据行、500 列和 2,000 万数据单元格**，以先达到的限制为准。例如 500 列最多允许 40,000 行。表头后需至少一条数据记录。

上传界面先显示文件传输百分比，传输结束后提示正在校验并计算全量统计。预览按页读取。预处理在内存中执行，默认另限 **64 MiB 和 1,000 万数据单元格**。超过预处理预算的数据仍可分页查看、运行质量检查和导出。详见[容量配置](docs/ARCHITECTURE.md#容量配置)。

## 检查数据质量

选中数据集后，点击左侧 **数据质量**。可上传[八行合成数据](docs/examples/quality_example.csv)，按[核对步骤](docs/PRODUCT.md#合成数据示例)检查缺失、重复、潜在异常和时间断点。

![质量概览显示 1 个缺失单元格和 2 条重复记录](docs/screenshots/quality-overview.jpg)

| 视图 | 操作与解读 |
| --- | --- |
| 质量概览 | 核对行列规模、缺失单元格及比例、含缺失行、完全重复行、潜在异常单元格和常量字段。概览对所有数值列固定使用 1.5 倍 IQR。 |
| 缺失值 | 搜索、筛选和排序字段，结合柱状图与热力图查看缺失位置。热力图按原记录顺序聚合为最多 50 段。 |
| 重复值 | 比较全部字段或指定字段组合。若三行匹配，重复记录数为 3，每组留一条时的冗余数为 2。 |
| 异常值 | 选择数值字段、IQR 或 Z-Score 并设置阈值，结合箱线图和标记行核对原始记录。 |
| 字段质量 | 查看有效值中的唯一值比例、样本方差与标准差，按测量单位设置低方差阈值。 |
| 时间序列 | 选择 ISO 日期或日期时间字段、可选分组和固定采样间隔。无时区的时间按 UTC 处理。检查每组的重复、偏离网格和连续缺失区间。 |

各视图的 **方法与 Python** 提供原理、公式、参数、适用场景、注意事项和示例代码。示例使用原 CSV 的文件名与当前所选参数，运行前请切到原文件所在目录或修改代码中的路径。内置企鹅示例位于 `backend/app/sample/`。检查结果只用于核实数据，原件保持不变。

数值统计采用双精度。精度检查未通过的列按文本统计，包括可能合并的相邻超大整数。预览保留原文，重复检测按去除首尾空白后的文本比较。时间连续性基于固定秒数间隔。

## 预处理与版本复现

![DataLens 合成样本演示：上传 CSV、查看质量、中位数填充、整行去重、对比预览、下载 Python 脚本。](docs/screenshots/workflow.gif)

1. 打开 **数据预处理**。用八行样例选择 `value` 中位数填充（10），点击 **添加步骤**，选择 **重复值处理**，留空组合字段以整行去重。点击 **运行预览**，核对行数 8 → 7、列数 4 → 4、缺失单元格 1 → 0。两张表各显示前 10 行，统计覆盖全表。
2. 选中步骤可改参数，**撤销末步** 移除最后追加的一步。修改后重新运行预览。展开 **处理配置** 保存有名称的流程，在其他字段兼容的数据集上可加载配置并重新拟合。
3. 展开 **Python 处理脚本** 下载 `process.py`。在后端依赖环境执行 `python process.py input.csv output.csv`，传入预览时所用父版本的 CSV 和新的输出路径。脚本校验输入和结果的 SHA-256。终端或管道无法表示的字符在摘要中以 `\u6c49` 等形式显示，CSV 以 UTF-8 写入。
4. 确认变更后点击 **保存为派生数据集**，工作台会打开新版本。用 **导出当前 CSV** 下载当前版本。在 **处理历史** 查看来源、父版本、时间、参数、变化及校验值。CSV 仅含表头和记录，显式类型由本地元数据保存。

![中位数填充与整行去重的处理前后对照](docs/screenshots/processing.jpg)

支持缺失处理、去重、潜在异常标记或处理、字段管理、类型转换、条件筛选、缩放与编码。统计参数在当前表上拟合。预测研究须先划分数据，仅在训练集拟合。后向填充、插值会使用未来信息。八行样例第 4 行属于 A 站，下一行属于 B 站，直接线性插值会跨站得到 10.5。真实序列请先拆分站点、按时间升序排列并核实等间隔，再逐组处理。[处理规则](docs/ARCHITECTURE.md#数据预处理与版本接口)

## 数据位置

原始与派生文件保存在 `backend/data/uploads/`，SQLite 元数据、统计、版本和配置保存在 `backend/data/datasets.sqlite3`。重启后可以重新打开各个版本。需要迁移或备份时，先停止后端，再复制整个数据目录。若需指定存储位置，在启动后端前用 PowerShell 设置仓库外的绝对路径。

```powershell
$env:DATALENS_DATA_DIR = Join-Path $env:LOCALAPPDATA 'DataLens\workspace'
```

用户文件与运行数据均保存在本机。V0.3 面向单用户，在回环地址运行。

## 测试与构建

在 `backend/` 中运行后端测试。

```powershell
.\.venv\Scripts\python.exe -m pytest
```

在 `frontend/` 中运行前端测试和生产构建。

```powershell
npm.cmd test
npm.cmd run build
```

构建产物在 `frontend/dist/`。需要验证构建版时，在后端运行期间执行 `npm.cmd run preview`，再打开 `http://127.0.0.1:4173/`。

Windows 下可在 `backend/` 运行 `.\.venv\Scripts\python.exe benchmark.py`。脚本用独立临时目录和有界测试参数处理 42 万行 × 19 列合成数据。日常服务沿用上面的默认限制。

测试命令、合成数据核对、浏览器检查和依赖审计见[验收记录](docs/VERIFICATION.md)。提交前请对照忽略规则检查暂存内容，排除上传文件、数据库、本地凭据和构建产物。参见 [.gitignore](.gitignore)。

## 技术架构与项目目录

前端使用 Vue 3、TypeScript、Vite、Element Plus 和 ECharts。FastAPI 接收 CSV，使用 Pandas 和 NumPy 计算统计结果，调用预处理与脚本生成模块，通过 SQLite 保存元数据。服务面向回环地址上的本机单用户，Docker 通过 Nginx 提供同源访问。

```text
backend/app/       FastAPI 路由、CSV/统计、质量、预处理、存储
backend/tests/     后端单元测试与接口测试
frontend/src/      Vue 页面、共享 API 类型、质量与预处理视图
docs/              产品、架构/API、验收、示例和界面预览
.github/           CI、Issue 表单和 Pull Request 模板
docker/            后端镜像、前端镜像和 Nginx 代理
scripts/           Windows 一键启动脚本
```

## 使用 Docker 运行

运行 `docker compose config` 和 `docker compose up --build`，再打开 `http://127.0.0.1:8080/`。命名卷保存 SQLite 和 CSV。执行 `docker compose down` 停止服务并保留卷。

Compose 传递容量环境变量，Nginx 请求体上限为 200 MiB。数据卷需为原件、派生文件和分析临时文件留出空间。参见[容量配置](docs/ARCHITECTURE.md#容量配置)。

## 路线图、贡献与已知限制

V0.1 是 CSV 工作台，V0.2 是数据质量分析，V0.3 是预处理和版本历史。V0.4 探索性可视化及后续科研分析阶段仍在规划，本版本尚未实现。参见[路线图](docs/ROADMAP.md)和[首发候选说明](docs/RELEASE_NOTES_0.3.1.md)。

[产品说明](docs/PRODUCT.md) · [开发进度](docs/PROGRESS.md) · [更新日志](CHANGELOG.md)

提交 Pull Request 前请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md)，报告漏洞前请阅读 [`SECURITY.md`](SECURITY.md)。V0.3 面向本地单用户，预处理受独立内存预算约束，时间连续性采用固定秒数间隔，插值沿当前行序执行。完整统计口径和限制见架构与进度文档。

## 故障排查

| 现象 | 检查方法 |
| --- | --- |
| `python` 跳转到 Microsoft Store | 使用 `py -3.12` 或已安装的 Python 3.12 的绝对路径。 |
| PowerShell 拒绝运行 `npm.ps1` | 使用文档里的 `npm.cmd` 命令。 |
| 工作台无法读取数据 | 直接打开后端健康检查，检查 Windows 上的 8000 端口和后端日志。 |
| 8000 或 5173 端口已被占用 | 后端若改用 `--port 8172`，请在前端窗口先运行 `$env:DATALENS_API_PORT = '8172'`，再启动开发或预览服务。前端开发端口可用 `npm.cmd run dev -- --port 5174` 调整。 |
| CSV 编码、列名或行宽错误 | 将文件另存为 UTF-8 逗号分隔 CSV，确认表头列名唯一且每条记录与表头列数一致。 |
