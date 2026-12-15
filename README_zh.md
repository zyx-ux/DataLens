# DataLens

DataLens 是面向科研人员、大学生和数据分析初学者的本地数据分析工作台。V0.3 提供从 CSV 导入、分页预览、类型识别、描述统计和只读质量分析到预处理、派生版本与 Python 复现的工作流程。首次打开可直接查看内置合成企鹅数据。

[English](README.md) · [长期开发规范](AGENTS.md) · [产品说明](docs/PRODUCT.md) · [架构与 API](docs/ARCHITECTURE.md) · [路线图](docs/ROADMAP.md) · [开发进度](docs/PROGRESS.md) · [验收记录](docs/VERIFICATION.md) · [更新日志](CHANGELOG.md)

在仓库根目录运行 `git show --no-patch v0.3.0` 可查看本地附注标签及对应提交。

## 在 Windows 本地运行

1. 安装 64 位 Python 3.12、Node.js 22.12 或更新版本以及 Git。安装后重新打开 PowerShell，使用 `py -3.12 --version`、`node --version`、`npm.cmd --version` 和 `git --version` 确认命令可用。
2. 打开两个 PowerShell 窗口，将它们都切到仓库根目录，例如 `Set-Location D:\DataLens`。

### 窗口一 · 后端

```powershell
Set-Location .\backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

没有 `py` 时，用 `python --version` 确认版本为 3.12，再执行 `python -m venv .venv`。如果 `python` 打开 Microsoft Store，请检查 Python 是否已安装，或用已安装的 Python 3.12 可执行文件绝对路径执行 `-m venv .venv`。上面的命令使用虚拟环境中的 Python，可以直接运行。仅运行产品时，也可安装 `requirements.txt`。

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

单个文件上限为 10 MiB（10,485,760 字节）。每个数据集最多 100,000 行、128 列和 500,000 个数据单元格，同时受三个上限约束。表头后需至少一条数据记录。

## 检查数据质量

选中数据集后，点击左侧 **数据质量**。可上传[八行合成数据](docs/examples/quality_example.csv)，按[核对步骤](docs/PRODUCT.md#合成数据示例)检查缺失、重复、潜在异常和时间断点。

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

1. 打开 **数据预处理**。用八行样例选择 `value` 中位数填充，添加一步整行去重。点击 **运行预览**，核对行数 8 → 7、列数 4 → 4、缺失单元格 1 → 0。两张表各显示前 10 行，统计覆盖全表。
2. 选中步骤可改参数，**撤销末步** 移除最后追加的一步。修改后重新运行预览。展开 **处理配置** 保存有名称的流程，在其他字段兼容的数据集上可加载配置并重新拟合。
3. 展开 **Python 处理脚本** 下载 `process.py`。在后端依赖环境执行 `python process.py input.csv output.csv`，传入预览时所用父版本的 CSV 和新的输出路径。脚本校验输入和结果的 SHA-256。
4. 确认变更后点击 **保存为派生数据集**，工作台会打开新版本。用 **导出当前 CSV** 下载当前版本。在 **处理历史** 查看来源、父版本、时间、参数、变化及校验值。CSV 仅含表头和记录，显式类型由本地元数据保存。

支持缺失处理、去重、潜在异常标记或处理、字段管理、类型转换、条件筛选、缩放与编码。统计参数在当前表上拟合。预测研究须先划分数据，仅在训练集拟合。后向填充、插值会使用未来信息，插值前请确认行序为同一等间隔序列。详见[处理规则](docs/ARCHITECTURE.md#数据预处理与版本接口)。

## 数据位置

原始与派生文件保存在 `backend/data/uploads/`，SQLite 元数据、统计、版本和配置保存在 `backend/data/datasets.sqlite3`。重启后可以重新打开各个版本。需要迁移或备份时，先停止后端，再复制整个数据目录。若需指定存储位置，在启动后端前用 PowerShell 设置仓库外的绝对路径。

```powershell
$env:DATALENS_DATA_DIR = 'D:\DataLensWorkspaceData'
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

| 现象 | 检查方法 |
| --- | --- |
| `python` 跳转到 Microsoft Store | 使用 `py -3.12` 或已安装的 Python 3.12 的绝对路径。 |
| PowerShell 拒绝运行 `npm.ps1` | 使用文档里的 `npm.cmd` 命令。 |
| 工作台无法读取数据 | 直接打开后端健康检查，检查 Windows 上的 8000 端口和后端日志。 |
| 8000 或 5173 端口已被占用 | 后端若改用 `--port 8172`，请在前端窗口先运行 `$env:DATALENS_API_PORT = '8172'`，再启动开发或预览服务。前端开发端口可用 `npm.cmd run dev -- --port 5174` 调整。 |
| CSV 编码、列名或行宽错误 | 将文件另存为 UTF-8 逗号分隔 CSV，确认表头列名唯一且每条记录与表头列数一致。 |
