# DataLens V0.3 架构与 API

## 模块

| 位置 | 职责 |
| --- | --- |
| `frontend/src/App.vue` | 数据集切换、工作区导航、分页表格、字段类型与描述性统计视图。 |
| `frontend/src/components/` | Element Plus 上传对话框和使用 ECharts 绘制的缺失值图。 |
| `frontend/src/quality/` | 质量分析视图、图表、筛选与排序、参数变更后的请求管理、方法说明与 Python 示例。 |
| `frontend/src/processing/` | 流水线编辑、参数与方法、预览变化、历史、配置与脚本下载。 |
| `frontend/src/api.ts` | 同源 API 客户端和 TypeScript 响应类型。 |
| `backend/app/main.py` | FastAPI 应用、流式上传大小检查以及 API 路由。 |
| `backend/app/csv_analysis.py` | CSV 校验、完整列的类型推断和统计计算。 |
| `backend/app/quality.py` | 概览、缺失值聚合、重复检测、数值异常检测和字段质量指标。 |
| `backend/app/time_quality.py` | 时间解析、分组、重复时间与固定频率缺口分析。 |
| `backend/app/store.py` | SQLite 数据集摘要、同源版本记录、配置、CSV 持久化和预览分页。 |
| `backend/app/capacity.py`、`backend/app/file_analysis.py` | 导入与预处理预算、分批落盘的精确统计、重复检查和字段投影。 |
| `backend/app/preprocess.py`、`processing.py`、`script.py` | 严格的步骤参数、预览校验、变换算法和独立脚本打包。 |
| `backend/tests/`、`frontend/src/**/*.test.ts` | 算法、持久化、API、前端格式化、请求与质量分析测试。 |

Vue 通过 Vite 的 `/api` 代理访问 FastAPI。后端分块写入临时上传文件并计算 SHA-256，逐条校验 UTF-8 CSV。校验和列统计完成后，将临时文件移动到原件路径，并在同一次 SQLite 事务中保存摘要和分页索引。失败时清理对应暂存文件。导出先以有界缓冲区校验 SHA-256，再分块返回文件。

数据集概要和描述性统计读取 SQLite 快照。预览和质量分析通过 `DatasetStore.read_data` 按 ID 读取 CSV。内置示例在启动时读取字节，每次变换单独解析。旧版 `datasets` 表可继续使用。缺少 SHA-256 的旧摘要在读取时用原件重新计算，以修正历史精度问题，原记录保留。旧文件首次读取之前的完整性无法追溯。

## CSV 与统计口径

- 接受逗号分隔的 UTF-8 或 UTF-8 BOM 文件，支持引号字段内的逗号和换行。列名去除首尾空白后需要非空且唯一。跳过无字段的空白记录，带有分隔符且字段数正确的空记录计入行数。
- 预览 API 保留记录顺序和单元格原文。统计前去除首尾空白，空串计为缺失，`NA` 等字面量仍作为数据值。数据集缺失率使用缺失单元格数除以行数与列数的乘积。
- 使用每列所有非缺失项，按布尔、数值、ISO 日期时间、文本的顺序识别。布尔值支持不区分大小写的 `true` 和 `false`。数值支持整数、小数和科学计数法，带前导零的值如 `001` 按文本处理。整列均空时标记为空列。
- 所有字段统计有效值、缺失值和唯一值。布尔值按规范化后的值去重，数值按解析后的值去重，其他类型按去除首尾空白后的文本去重。非数值字段展示最高频值及频数，频数并列时展示其中一个。
- 数值字段额外统计均值、样本标准差（`ddof=1`）、最小值、Q1、中位数、Q3 和最大值。四分位数使用线性插值。样本不足或结果无法用有限浮点数表示时，相关统计值为 `null`。聚合值使用双精度浮点表示，超大整数或高精度十进制测量值应以预览中的原文字面值为准。
- V0.3 在 `astype(float)` 前逐值检查有限性及十进制值与浮点最短表示的往返一致性。对绝对值 ≥ 2⁵³ 的整数字面量及数量级至 10¹⁹ 的大数额外验证二进制精确性和绝对值 < 2⁶⁴。整列有任一值失败时使用文本统计，唯一值和常量按去首尾空白的文本判定，跳过浮点聚合和异常检测。预处理的数值拟合和强制数值转换遇到精度风险时报错，数值条件筛选使用 Decimal。可接受的浮点测量及统计结果仍有双精度舍入误差，界面显示另有格式化舍入。

## HTTP API

| 方法与路径 | 用途 |
| --- | --- |
| `GET /api/health` | 返回服务状态。 |
| `GET /api/config` | 返回 `max_upload_bytes`、`max_rows`、`max_columns`、`max_cells`、`max_work_bytes`、`max_work_cells`。 |
| `GET /api/datasets` | 返回本地数据集与内置示例的列表。 |
| `POST /api/datasets?filename=example.csv` | 请求体直接提供 CSV 字节，`Content-Type` 使用 `text/csv` 或 `application/octet-stream`。成功返回 `201` 和数据集概要。文件名应进行 URL 编码。 |
| `GET /api/datasets/{id}` | 返回数据集和列统计，示例 ID 为 `sample`。 |
| `GET /api/datasets/{id}/rows?page=1&page_size=10` | 返回 1-based 页码、页大小、总行数、按表头顺序排列的行数组。`page_size` 范围为 1–100。超过最后一页返回空行数组。 |
| `GET /api/datasets/{id}/quality` | 返回全表质量概览、字段统计和热力图分段。 |
| `POST /api/datasets/{id}/quality/duplicates` | 按整行或指定字段组合计算重复与冗余。 |
| `POST /api/datasets/{id}/quality/outliers` | 对单个数值字段计算异常阈值、标记和箱线图数据。 |
| `POST /api/datasets/{id}/quality/time` | 按指定频率分析时间序列，返回全表统计和当前页分组。 |

上传按实际接收字节数执行[容量配置](#容量配置)，提前拒绝超限的 `Content-Length`。单条逻辑记录限 10,485,760 个字符，单字段还受 Python CSV 解析器限制。格式错误返回 `400`，容量超限返回 `413`，媒体类型不支持返回 `415`，不存在的 ID 返回 `404`，原件不可读返回 `500`，分析临时文件无法读写时返回 `507`。

新数据每 512 条逻辑记录保存一个定位点，分页在校验文件摘要后从定位点读取所需记录。索引匹配对应的 SHA-256，正常翻页只解码一个索引步长以内的跳过记录及当前页。旧数据没有索引时按行跳过，原件及版本关系可继续读取。分页可传 `max_cell_chars`（1–4,096）截短返回的长文本，并在 `truncated_cells` 报告数量。浏览器使用 512 字符上限，导出保留完整内容。

## 质量分析接口

质量分析的三个 POST 请求都使用 `Content-Type: application/json`，请求体必须为 JSON 对象。字段名应与去除首尾空白的表头一致。参数类型、范围或额外属性不符合要求时返回 `422 invalid_parameters`，所选字段不存在、重复或不适用时返回 `422 invalid_field`。这些错误的响应包含 `code` 和 `message`。预览等接口的查询参数校验错误沿用 FastAPI 的 `422 detail`。

所有成功结果的比例用 0–1 小数表示。预览行号从 1 开始，指跳过表头及无字段空行后的数据记录序号。带引号的跨行字段占一条记录。预览数量和分页只限制返回的明细，统计使用全部记录。以下请求示例使用[合成数据示例](PRODUCT.md#合成数据示例)的字段。

### 概览、缺失值与字段质量

`GET /api/datasets/{id}/quality` 无需请求体，返回以下属性。

| 属性 | 含义 |
| --- | --- |
| `row_count`、`column_count` | 数据行数 N、字段数 C。 |
| `missing_cells`、`missing_rate`、`missing_rows` | 缺失单元格数 M、M / (N × C)、至少含一个缺失单元格的行数。 |
| `duplicate_rows`、`redundant_rows` | 比较全部字段得到的重复记录总数与冗余数。 |
| `outlier_count` | 所有数值列按 1.5 倍 IQR 标记的单元格总数。同一行可以有多个标记。单列的自定义检测参数不改变概览。 |
| `constant_fields` | 只有一个不同有效值的字段数，包含非数值字段。全缺失字段不计入。 |
| `fields` | 按表头顺序排列的逐列质量指标。 |
| `heatmap` | 按原记录顺序排列的分段缺失数。 |

每个 `fields` 元素包含 `name`、`type`、有效值数 `count`、缺失数 `missing`、字段缺失率 `missing_rate = missing / N`、唯一值数 `unique` 和唯一值比例 `unique_rate = unique / count`。全缺失列的唯一值数为 0，唯一值比例为 `null`。`constant` 由 `unique == 1` 判定。`outlier_count` 为该列固定 IQR 口径的潜在异常数，非数值列返回 0。

数值列返回样本方差 `variance = Σ(xᵢ − x̄)² / (count − 1)` 和样本标准差 `std = √variance`。非数值列、有效值不足两个或结果超出浮点表示范围时，相应值为 `null`。`zero_variance` 仅在方差可计算且为 0 时为真。前端用 `0 < variance ≤ 阈值` 判断低方差，默认阈值为 0.01。方差单位是原单位的平方，应按具体测量尺度调整。

热力图每段包含 `⌈N / 50⌉` 行，末段按实际长度计算，至多返回 50 段。每段的 `start` 和 `end` 均为包含端点的数据行号。`missing` 是按原字段顺序排列的缺失数数组。第 j 列的着色值为 `missing[j] / (end − start + 1)`。聚合覆盖全表，无随机抽样。

### 重复值

`POST /api/datasets/{id}/quality/duplicates` 接受最多 500 个互不重复的存在字段。传 `{}` 或 `{"fields":[]}` 比较整行。检查站点与时间组合时可发送以下请求体。

```json
{"fields":["site","time"]}
```

逐字段比较去除首尾空白后的文本，区分大小写。空值彼此匹配，`1` 和 `1.0` 视为不同文本。返回实际比较的 `fields` 和大小至少为 2 的重复组数 `group_count`。对每个大小为 n 的重复组，`duplicate_rows` 累加 n，`redundant_rows` 累加 n − 1。两者除以全表行数分别得到 `duplicate_rate` 和 `redundant_rate`。

`preview` 按原顺序返回前 50 条参与重复的记录，每项包含 `row_number`、同组最早行号 `first_row`、组大小 `group_size` 和全部原始字段值 `values`。按部分字段比较时，同组其他字段可能不同，冗余数只是假设每组保留一条时可减少的行数。

### 潜在异常值

`POST /api/datasets/{id}/quality/outliers` 要求 `field` 为有有效值的整数或小数字段。`method` 默认为 `iqr`。`threshold` 必须是大于 0 且不超过 1,000,000 的有限数值。

```json
{"field":"value","method":"zscore","threshold":3}
```

| 方法 | 判定规则 |
| --- | --- |
| `iqr` | 倍数 k 默认 1.5。IQR = Q3 − Q1，边界为 Q1 − k × IQR 和 Q3 + k × IQR。IQR 为 0 时，偏离该共同分位数的观测会被标记。 |
| `zscore` | 阈值 t 默认 3。使用总体标准差 σ（`ddof=0`），边界为 μ − t × σ 和 μ + t × σ。σ 为 0 时不标记。 |

两种方法都排除缺失值，只标记严格越界的观测。响应回显 `field`、`method` 和 `threshold`，返回有效数 `count`、标记数 `outlier_count`、边界 `lower` 和 `upper`。边界超出有限浮点范围时返回 `null`。`box` 依次为最小值、Q1、中位数、Q3、最大值，箱须延伸至观测极值。检测边界单独给出。`preview` 按原顺序返回前 100 个标记点的 `row_number`、`value` 和 `direction`。`direction` 为 `lower` 或 `upper`，直接保留检测过程判定的下侧或上侧方向，前端据此展示。极端浮点值下显示边界可能舍入到观测值，不能用显示边界重新推断异常方向。潜在异常需结合实验背景判断。

### 时间序列

`POST /api/datasets/{id}/quality/time` 接受以下参数。

```json
{"field":"time","group_field":"site","interval_seconds":86400,"page":1,"page_size":20}
```

- `field` 必填，可选含部分无效时间的文本字段。`group_field` 可省略或传 `null`，表示整表作为一组。指定时需与时间字段不同，按去除首尾空白后的文本分组，空值单列一组。
- `interval_seconds` 是 1–31,536,000 的整数，默认 86,400 秒。前端将秒、分、小时、天或周换算为固定秒数。自然月、工作日和夏令时规则不在固定间隔模型内。
- `page` 范围为 1–1,000,000，默认 1。`page_size` 范围为 1–100，默认 20。按分组首次出现顺序分页，超出末页时返回空的 `groups`。

时间文本去除首尾空白后按 ISO 日期或日期时间解析，例如 `2026-01-01`、`2026-01-01T08:00:00+08:00`。仅日期按午夜，无时区按 UTC，有偏移量时转换到 UTC。时间精度为微秒。同一组内指向同一 UTC 时刻的记录视为时间重复。缺失和解析失败分别统计，均不参与重复和连续性判断。

每组取最早有效时刻 a、最晚有效时刻 b，预期间隔为 Δ。组内有至少两个不同有效时刻时，预期采样点为 `a + i × Δ`，整数 i 从 0 到 `⌊(b − a) / Δ⌋`。缺失点数等于预期点数减去网格上实际出现的不同时间点数。未对齐的时刻单独计数，不能填补网格缺口。检查范围止于最后观测，不推算观测范围外的缺口。

响应回显请求参数，另含 `group_count`、全表汇总 `totals` 和当前页的 `groups`。汇总和每个分组都包含下列统计，除 `max_gap` 取最大值外，汇总均按组相加。

| 属性 | 含义 |
| --- | --- |
| `row_count`、`valid_count`、`missing_count`、`invalid_count` | 原记录数、解析成功的记录数（含重复）、空值数、非空但解析失败的记录数。 |
| `unique_count`、`duplicate_rows`、`redundant_rows` | 不同有效时刻数、参与时间重复的行数、同一时刻只保留第一条时的冗余行数。 |
| `off_grid_count`、`missing_points` | 偏离预期网格的不同有效时刻数、缺失采样点数。 |
| `gap_count`、`max_gap` | 连续缺失区间数、最长区间的缺失点数，无缺口时均为 0。 |
| `analyzable_groups` | 具备连续性判断条件的组数，单组为 0 或 1。为 0 时即使缺失点数为 0，也无法判断序列连续。 |

每个分组另含 `group`（未分组为 `null`，空分组为 `""`）、最早与最晚有效时间 `start` 和 `end`（无有效时间为 `null`），以及按时间排序的前 20 个缺失区间 `gaps`。区间以 UTC 返回首个和末个缺失点的时间 `start`、`end`，`length` 为包含两端的缺失点数。

## 数据预处理与版本接口

`POST /api/datasets/{id}/preview` 使用 JSON。`steps` 是 1–32 个按顺序执行的操作，每个操作的 `op` 决定允许的参数。字段按上一步输出选择。除 `deduplicate` 使用 `fields` 外均需 `field`。字符串默认最多 4,096 字符。示例采用八行样本。

```json
{
  "steps": [
    {"op":"missing","field":"value","method":"median"},
    {"op":"deduplicate","fields":[]}
  ]
}
```

响应的 `before` 与 `after` 各含 `columns`、`rows`，按各自顺序取前 10 条。删除行后相同显示位置可能对应不同样本。`changes` 为有序步骤记录，包含 `step`、`affected` 和处理前后 `before`、`after` 三项全表计数 `rows`、`columns`、`missing`。涉及行数按填充、删除、异常命中、编码或缩放的有效记录计，字段操作按涉及整列的记录数计。`preview_hash` 绑定父 ID、输入 SHA-256、规范化步骤和结果字节。`script` 为完整 Python 文本。预览仅在内存中执行。

| `op` | 参数与计算规则 |
| --- | --- |
| `missing` | `method` 取 `delete` 删除本列缺失行，`constant` 用非空 `value`，`mean` 用 Σxᵢ/n，`median` 取排序中点、偶数取两中项均值，`mode` 取最高频文本、并列取先出现者。拟合仅用有效值，全缺失时统计填充报错。 |
| `missing` 顺序方法 | `forward`、`backward` 复制最近前项或后项的有效文本。`linear` 按当前行号计算 xᵢ = xₐ + (xᵦ − xₐ)(i − a)/(b − a)，a、b 是两侧最近有效行。没有所需邻居时保留缺失。按当前行序处理全表，不自动排序、分组或外推。 |
| `deduplicate` | `fields` 为空或省略时比较整行，组合字段须互异。沿用质量分析的文本比较，每组留最早一条。 |
| `outliers` | `method` 为 `iqr` 或 `zscore`，`threshold` 为 (0, 10⁶]，沿用质量分析的严格越界和总体标准差。`action` 为 `mark` 追加 `{field}_outlier` 布尔列（缺失留空）、`delete` 删除越界行、`clip` 截至最近边界。边界舍入后无法区分时阻止截断。 |
| `drop`、`rename`、`move` | 删除后至少留一列。新 `name` 最多 128 字符且唯一。`position` 从 1 开始，其他字段相对顺序保留。 |
| `convert` | `target` 为 `text`、`number`、`integer`、`boolean`、`datetime`。保留缺失。文本保留原文。整数禁止截去小数。布尔接受 0、1、true、false。ISO 日期或时间转 UTC，最多 6 位小数秒，非法值报告当前步骤与记录序号。显式类型存于摘要 `types`，后续变换重算受影响列。 |
| `filter` | `kind` 为 `number`、`category` 或 `time`，`value` 使用字符串。`comparison` 为 `eq/ne/lt/le/gt/ge`，类别仅支持前两项且区分大小写。无时区按 UTC。排除该列缺失，非法值中止。 |
| `scale` | `method` 为 `zscore` 时 z = (x − μ)/σ，σ² = Σ(xᵢ − μ)²/n。`minmax` 为 (x − min)/(max − min)。只用有效值，保留缺失。零分母、全缺失或缩放合并不同数值时阻止执行。 |
| `encode` | `method` 为 `onehot` 时用 `{field}=类别` 指示列替换原列，缺失行各列为空。`ordinal` 按 `order` 顺序编码为 0…K−1。两者默认按去首尾空白的有效文本 Unicode 顺序，显式 `order` 需列全且互异。类别最多 128 个，每项最多 256 字符，历史记录实际顺序。展开前检查维度与列名冲突。 |

统计填充、缩放与编码分别通过 `fit_fill`、`fit_scale` 和 `fit_categories` 估计参数。当前仅在各步输入表上拟合。复用配置会重新拟合。预测分析须先划分数据并在训练集独立拟合，后向填充与插值可能泄漏未来信息。当前版本提供拟合函数接口，训练集管理属于后续范围。

| 路径 | 约定 |
| --- | --- |
| `POST /api/datasets/{id}/versions` | 在相同 `steps` 外传入 `filename`（以 `.csv` 结尾，最长 255 字符）和 `preview_hash`。从父版本重新执行并校验，成功返回 201 和新摘要。每次正式保存独立创建版本，包括相同内容。 |
| `GET /api/datasets/{id}/versions` | 同一根来源的所有派生版本，按写入顺序倒序。包含 `source_id`、`parent_id`、`id`、`parent_filename`、`filename`、UTC `created_at`、`changes`、`input_sha256` 和 `output_sha256`。 |
| `GET /api/datasets/{id}/csv` | 校验后以附件返回选中版本的字节。原件逐字节导出，派生结果为 UTF-8、逗号分隔、CRLF。CSV 本身不保存类型元数据。 |
| `GET /api/recipes`、`POST /api/recipes` | 查询或新建本地命名配置。请求和响应项为 `name`（1–80 字符）与 `steps`，创建返回 201。保存检查结构，执行时结合当前字段和数据校验。 |

SQLite 启动时按需增加 `versions`、`recipes`。新版本用随机 ID 排他创建 CSV，数据集摘要与历史在同一数据库事务提交。写入或提交异常时清理此次创建的文件。空结果、无效步骤或参数返回 422，文件超限返回 413，过期预览、文件摘要不符及配置重名返回 409。旧版数据集无原始上传摘要，校验基于本次读取时的原件。

脚本复用 CSV 解析、质量异常计算及处理引擎的源码，步骤按 Python 字面量嵌入。用 `python process.py input.csv output.csv` 执行，输入为本次预览的父版本。脚本校验输入与结果 SHA-256，输出以独占方式新建。写入后，摘要使用标准输出流的编码，对无法表示的字符使用反斜杠转义。CSV 字节与 SHA-256 仍由共享处理引擎的结果决定。多代版本可以从各自父版本复现。

## 运行约束

V0.3 面向单用户本机使用。应用依赖回环地址及本地文件权限，后端与前端默认分别监听 `127.0.0.1:8000` 和 `127.0.0.1:5173`。如 Uvicorn 改用 `--port 8172`，请在启动 Vite 开发或预览服务前设置 `$env:DATALENS_API_PORT = '8172'`。默认数据目录 `backend/data/` 由 Git 忽略。

### 容量配置

导入同时受四项上限约束。固定列数 C 时，最多读取 `min(max_rows, floor(max_cells/C))` 条数据记录。500 列允许 40,000 行。`GET /api/config` 返回当前值，前端显示容量、上传百分比及服务端校验与统计阶段。

| 环境变量 | 默认值 | 可配置上限 |
| --- | ---: | ---: |
| `DATALENS_MAX_UPLOAD_BYTES` | 209,715,200（200 MiB） | 209,715,200 |
| `DATALENS_MAX_ROWS` | 1,000,000 | 1,000,000 |
| `DATALENS_MAX_COLUMNS` | 500 | 500 |
| `DATALENS_MAX_CELLS` | 20,000,000 | 20,000,000 |
| `DATALENS_MAX_WORK_BYTES` | 67,108,864（64 MiB） | 209,715,200 |
| `DATALENS_MAX_WORK_CELLS` | 10,000,000 | 20,000,000 |

配置接受正整数，重启后生效。Windows 在启动 PowerShell 设置 $env 变量，Docker Compose 从环境或 .env 读取并传给后端。预处理预算在加载完整工作表前检查，超限返回 `413 processing_budget_exceeded`。派生结果还需满足当前导入限制及预处理的字节和单元格上限。增大工作预算前按数据文本长度、基数和算子测量内存，默认值与实测见[验收记录](VERIFICATION.md)。

上传和全表质量概览按字节批次将列文本写入数据目录下的 scratch，然后每次加载一列执行原有类型推断和精确统计。重复检查把完整规范化文本键写入临时 SQLite，按原顺序返回有上限的明细。异常和时间检查仅读入需要的字段。质量检查延迟至用户打开对应视图，统计覆盖完整数据集。单进程串行执行重型分析任务。高基数单列、时间分组和全表预处理仍可能增加内存用量，磁盘需为临时文件与派生结果保留额外空间。

### 本地容器边界

在仓库根目录执行 `docker compose config`，再执行 `docker compose up --build`。Nginx 将构建产物及 `/api/` 统一提供给 `127.0.0.1:8080`，限制 Host 为 `localhost` 或 `127.0.0.1`，请求体最多 200 MiB，后端响应读取超时为 600 秒。后端在容器内监听 `0.0.0.0:8000`，仅通过 Compose 网络访问。只将可信容器接入该网络。宿主机入口只绑定 IPv4 回环，应用依赖本机访问权限。

后端以 UID 10001 运行，SQLite 与 CSV 位于 `datalens-data` 命名卷的 `/app/data`，与 Windows 默认目录分离。用 `docker compose stop` 停服后备份整个卷，`docker compose down` 保留卷。迁移时保持文件属主可写。容器构建上下文由根目录 `.dockerignore` 按所需源码、配置与合成样本放行。镜像基础标签会随上游更新，版本锁针对应用依赖。

时间分析只对实际观察到的时刻去重、排序并计算网格索引差，无须创建完整时间轴。大数据集的吞吐取决于本机资源。备份需包含 SQLite 与原始及派生 CSV。
