# DataLens V0.2 架构与 API

## 模块

| 位置 | 职责 |
| --- | --- |
| `frontend/src/App.vue` | 数据集切换、工作区导航、分页表格、字段类型与描述性统计视图。 |
| `frontend/src/components/` | Element Plus 上传对话框和使用 ECharts 绘制的缺失值图。 |
| `frontend/src/quality/` | 质量分析视图、图表、筛选与排序、参数变更后的请求管理、方法说明与 Python 示例。 |
| `frontend/src/api.ts` | 同源 API 客户端和 TypeScript 响应类型。 |
| `backend/app/main.py` | FastAPI 应用、流式上传大小检查以及 API 路由。 |
| `backend/app/csv_analysis.py` | CSV 校验、完整列的类型推断和统计计算。 |
| `backend/app/quality.py` | 概览、缺失值聚合、重复检测、数值异常检测和字段质量指标。 |
| `backend/app/time_quality.py` | 时间解析、分组、重复时间与固定频率缺口分析。 |
| `backend/app/store.py` | SQLite 元数据、统计快照、原始文件持久化及预览分页。 |
| `backend/tests/`、`frontend/src/**/*.test.ts` | 算法、持久化、API、前端格式化、请求与质量分析测试。 |

Vue 通过 Vite 的 `/api` 代理访问 FastAPI。后端先限制上传请求体大小，再使用 Python `csv` 校验记录并保留单元格文本，用 Pandas 和 NumPy 计算列统计。校验和统计完成后，后端以服务端生成的 ID 写入原件并在 SQLite 记录统计快照。写入或数据库提交失败时清理对应的上传文件。

数据集概要和描述性统计读取 SQLite 快照。预览和质量分析通过 `DatasetStore.read_data` 按 ID 读取原始 CSV。内置示例在启动时从文件解析。质量分析函数只接收解析后的记录及参数，不写入原件或数据库。V0.1 的数据目录和表结构可继续使用，旧版描述性统计快照不会自动重算。

## CSV 与统计口径

- 接受逗号分隔的 UTF-8 或 UTF-8 BOM 文件，支持引号字段内的逗号和换行。列名去除首尾空白后需要非空且唯一。跳过无字段的空白记录，带有分隔符且字段数正确的空记录计入行数。
- 预览 API 保留记录顺序和单元格原文。统计前去除首尾空白，空串计为缺失，`NA` 等字面量仍作为数据值。数据集缺失率使用缺失单元格数除以行数与列数的乘积。
- 使用每列所有非缺失项，按布尔、数值、ISO 日期时间、文本的顺序识别。布尔值支持不区分大小写的 `true` 和 `false`。数值支持整数、小数和科学计数法，带前导零的值如 `001` 按文本处理。整列均空时标记为空列。
- 所有字段统计有效值、缺失值和唯一值。布尔值按规范化后的值去重，数值按解析后的值去重，其他类型按去除首尾空白后的文本去重。非数值字段展示最高频值及频数，频数并列时展示其中一个。
- 数值字段额外统计均值、样本标准差（`ddof=1`）、最小值、Q1、中位数、Q3 和最大值。四分位数使用线性插值。样本不足或结果无法用有限浮点数表示时，相关统计值为 `null`。聚合值使用双精度浮点表示，超大整数或高精度十进制测量值应以预览中的原文字面值为准。
- 数值列使用 `pd.to_numeric(errors="coerce")` 解析。超过有符号或无符号 64 位整数范围的数值可能转为浮点数，相邻的大整数可能变成同一解析值，影响唯一值数、常量判定及数值统计。对这类高精度标识或测量值，需要独立的精确数值工具核验。原始文本与按字段文本比较的重复检测不受此转换影响，Python 示例使用相同解析参数。

## HTTP API

| 方法与路径 | 用途 |
| --- | --- |
| `GET /api/health` | 返回服务状态。 |
| `GET /api/config` | 返回上传字节上限。 |
| `GET /api/datasets` | 返回本地数据集与内置示例的列表。 |
| `POST /api/datasets?filename=example.csv` | 请求体直接提供 CSV 字节，`Content-Type` 使用 `text/csv` 或 `application/octet-stream`。成功返回 `201` 和数据集概要。文件名应进行 URL 编码。 |
| `GET /api/datasets/{id}` | 返回数据集和列统计，示例 ID 为 `sample`。 |
| `GET /api/datasets/{id}/rows?page=1&page_size=10` | 返回 1-based 页码、页大小、总行数、按表头顺序排列的行数组。`page_size` 范围为 1–100。超过最后一页返回空行数组。 |
| `GET /api/datasets/{id}/quality` | 返回全表质量概览、字段统计和热力图分段。 |
| `POST /api/datasets/{id}/quality/duplicates` | 按整行或指定字段组合计算重复与冗余。 |
| `POST /api/datasets/{id}/quality/outliers` | 对单个数值字段计算异常阈值、标记和箱线图数据。 |
| `POST /api/datasets/{id}/quality/time` | 按指定频率分析时间序列，返回全表统计和当前页分组。 |

上传按实际读取字节数执行 10 MiB 上限，并提前拒绝超限的 `Content-Length`。数据集限制为 100,000 行、128 列、500,000 个数据单元格，单字段长度还受 Python CSV 解析器限制。格式错误、缺少表头或没有数据记录返回 `400`，文件或表格超限返回 `413`，媒体类型不支持返回 `415`，不存在的 ID 返回 `404`，已登记的原件无法读取返回 `500`。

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

`POST /api/datasets/{id}/quality/duplicates` 接受最多 128 个互不重复的字段。传 `{}` 或 `{"fields":[]}` 比较整行。检查站点与时间组合时可发送以下请求体。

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
- `page` 范围为 1–100,000，默认 1。`page_size` 范围为 1–100，默认 20。按分组首次出现顺序分页，超出末页时返回空的 `groups`。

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

## 运行约束

V0.2 面向单用户本机使用。应用依赖回环地址及本地文件权限，后端与前端默认分别监听 `127.0.0.1:8000` 和 `127.0.0.1:5173`。如 Uvicorn 改用 `--port 8172`，请在启动 Vite 开发或预览服务前设置 `$env:DATALENS_API_PORT = '8172'`。默认数据目录 `backend/data/` 由 Git 忽略。

上传在内存中校验并计算统计。预览与质量分析每次请求都解析有大小上限的上传原件。时间分析只对实际观察到的时刻去重、排序并计算网格索引差，无须创建完整时间轴。大数据集或并发访问的吞吐取决于本机资源。SQLite 快照与原件分开保存，备份时需要包含二者。
