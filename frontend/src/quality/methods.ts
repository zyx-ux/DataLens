export type QualityTab = 'overview' | 'missing' | 'duplicates' | 'outliers' | 'fields' | 'time'

export interface MethodOptions {
  filename: string
  fields: string[]
  field: string
  method: 'iqr' | 'zscore'
  threshold: number
  varianceThreshold: number
  timeField: string
  groupField: string | null
  intervalSeconds: number
  numericFields: string[]
  booleanFields: string[]
}

export interface Method {
  title: string
  principle: string
  formula: string
  parameters: string
  usage: string
  caution: string
  code: string
}

// Only interpolate file and column names as quoted literals, including multiline CSV headers.
function literal(value: string | string[] | null) {
  if (value === null) return 'None'
  return JSON.stringify(value).replace(/[\u0085\u2028-\u202e\u2066-\u2069]/g,
    char => '\\u' + char.charCodeAt(0).toString(16).padStart(4, '0'))
}

function loadCsv(filename: string, imports = '') {
  return `import csv
import pandas as pd
${imports}
# 请在原 CSV 所在目录运行，或修改文件路径
with open(${literal(filename)}, encoding="utf-8-sig", newline="") as f:
    reader = csv.reader(f, strict=True)
    names = [name.strip() for name in next(reader)]
    rows = [row for row in reader if row]
    df = pd.DataFrame(rows, columns=names, dtype="str")
if df.empty:
    raise SystemExit("请使用包含数据行的 CSV")
df = df.apply(lambda col: col.str.strip())

`
}

function typedColumns(o: MethodOptions) {
  return `numeric = ${literal(o.numericFields)}
boolean = ${literal(o.booleanFields)}

def valid(name):
    x = df.loc[df[name] != "", name]
    if name in numeric:
        return pd.to_numeric(x, errors="coerce")
    if name in boolean:
        return x.str.casefold()
    return x

`
}

function numericCsv(filename: string) {
  return loadCsv(filename, 'import numpy as np\n') + `# 先缩放极端量级，避免中间结果超出浮点范围
def scaled(series):
    x = series.to_numpy(dtype=float)
    m = float(np.abs(x).max())
    scale = m if m > 1e150 or 0 < m < 1e-130 else 1.0
    return x / scale, scale

`
}

const box = '箱线图按最小值、Q1、中位数、Q3、最大值绘制，分位数采用线性插值。'

function outliers(o: MethodOptions): Method {
  const selected = o.field ? `对「${o.field}」的非缺失数值计算。` : '请先选择数值字段。'
  const zscore = o.method === 'zscore'
  const valid = Number.isFinite(o.threshold) && o.threshold > 0 && o.threshold <= 1e6
  const threshold = valid ? o.threshold : (zscore ? 3 : 1.5)
  const note = valid ? '' : '当前参数无效，示例使用默认值。'
  const code = numericCsv(o.filename) + `field = ${literal(o.field)}
if not field:
    raise SystemExit("请先选择数值字段")
x = pd.to_numeric(df.loc[df[field] != "", field], errors="coerce")
y, scale = scaled(x)
q1, median, q3 = np.quantile(y, [0.25, 0.5, 0.75]).tolist()
threshold = ${threshold}
${zscore ? `d = y - median  # 先平移，减少近似常量列的舍入误差
margin = threshold * d.std(ddof=0)
flags = np.abs(d - d.mean()) > margin` : `margin = threshold * (q3 - q1)
flags = (y < q1 - margin) | (y > q3 + margin)`}
print("箱线图五数", x.min(), q1 * scale, median * scale, q3 * scale, x.max())
print("潜在异常值数量", int(flags.sum()))
indices = x.index[flags][:100]
print("数据行号与数值", list(zip(indices + 1, x.loc[indices])))`
  if (zscore) {
    return {
      title: 'Z-Score 标准分数法',
      principle: '用总体标准差衡量观测值与均值的距离。只标记绝对标准分数超过阈值的观测。',
      formula: 'μ = Σxᵢ / n，σ = √[Σ(xᵢ − μ)² / n]，|Zᵢ| = |(xᵢ − μ) / σ| > t',
      parameters: `${selected}${note}阈值 t = ${threshold}，n 为有效值数。σ 为 0 时不标记。${box}`,
      usage: '适合近似正态分布、量纲相同的重复测量。',
      caution: '偏态、极端值或样本过少会影响均值和标准差。请结合实验记录核实标记。',
      code,
    }
  }
  return {
    title: 'IQR 四分位距法',
    principle: '用中间 50% 数据的跨度确定上下界，标记严格落在区间外的观测。',
    formula: 'IQR = Q3 − Q1，x < Q1 − k × IQR 或 x > Q3 + k × IQR',
    parameters: `${selected}${note}倍数 k = ${threshold}，Q1 和 Q3 为第 25、75 百分位数。${box}`,
    usage: '适合检查偏态分布或含极端值的连续测量。',
    caution: 'IQR 为 0 时，偏离共同四分位数的值都可能被标记。请先核实成因，再决定如何处理。',
    code,
  }
}

function time(o: MethodOptions): Method {
  const selected = o.timeField ? `时间字段「${o.timeField}」。` : '请先选择时间字段。'
  const grouping = o.groupField ? `按「${o.groupField}」去除首尾空白后的文本分组，空值单列一组。` : '整表作为一组。'
  const interval = Number.isInteger(o.intervalSeconds) && o.intervalSeconds >= 1 && o.intervalSeconds <= 31536000
    ? o.intervalSeconds : null
  return {
    title: '时间序列连续性与重复检测',
    principle: '将 ISO 日期或日期时间统一到 UTC，每组从最早时间起按固定间隔推算至最晚时间。网格上连续空出的采样位置构成一个缺失区间。',
    formula: '预期点数 E = ⌊(t最大 − t最小) / Δt⌋ + 1，缺失点数 = E − 对齐的不同时间点数，最大连续缺失长度 = 各缺失区间点数的最大值',
    parameters: `${selected}${grouping}${interval ? '' : '当前间隔无效，示例按天计算。'}Δt = ${interval ?? 86400} 秒。无时区按 UTC 解析。空值与解析失败分开统计，同一时刻出现多次时计入全部重复记录，每个时刻保留一条后其余为冗余。`,
    usage: '适合固定频率的仪器采样和传感器日志。每组至少需要两个不同的有效时间点才能判断连续性。',
    caution: '偏离采样网格的时间点按不同时间计数，不能填补缺口。首尾观测范围外不推算。自然月、节假日与夏令时可能产生额外间隔。',
    code: loadCsv(o.filename, `import re
from collections import Counter
from datetime import UTC, datetime, timedelta
`) + `field = ${literal(o.timeField)}
group = ${literal(o.groupField)}
step = timedelta(seconds=${interval ?? 86400})
if not field:
    raise SystemExit("请先选择时间字段")
iso = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}(?:[T ][0-9]{2}:[0-9]{2}.*)?")
groups = df.groupby(group, sort=False) if group is not None else [(None, df)]
for key, part in groups:
    counts = Counter()
    missing = invalid = 0
    for text in part[field]:
        if not text:
            missing += 1
            continue
        try:
            if not iso.fullmatch(text):
                raise ValueError
            t = datetime.fromisoformat(text)
            utc = t.astimezone(UTC) if t.tzinfo else t.replace(tzinfo=UTC)
            counts[utc] += 1
        except (ValueError, OverflowError):
            invalid += 1
    print("组", key, "空值", missing, "解析失败", invalid)
    print("重复记录", sum(n for n in counts.values() if n > 1),
          "冗余", counts.total() - len(counts))
    if len(counts) < 2:
        print("有效时间点不足，无法判断连续性")
        continue
    start = min(counts)
    expected = (max(counts) - start) // step + 1
    slots = [(t - start) // step for t in sorted(counts) if (t - start) % step == timedelta(0)]
    print("偏离网格", len(counts) - len(slots), "缺失点", expected - len(slots))
    # 末尾追加右边界，计入最后一个观测未对齐时的尾部缺口
    gaps = [(start + (a + 1) * step, start + (b - 1) * step, b - a - 1)
            for a, b in zip(slots, slots[1:] + [expected]) if b > a + 1]
    print("区间数", len(gaps), "最大连续缺失", max((g[2] for g in gaps), default=0))
    print("缺失区间前 20 条", gaps[:20])`,
  }
}

export function getMethod(tab: QualityTab, o: MethodOptions): Method {
  switch (tab) {
    case 'overview':
      return {
        title: '数据质量概览',
        principle: '逐行、逐列检查整张表。去除首尾空白后，空串为缺失。含缺失值的行只计一次。所有字段文本均相同的行计为完全重复，包含每组首条。',
        formula: '总单元格数 = 行数 × 字段数，缺失率 = 缺失单元格数 / 总单元格数，IQR = Q3 − Q1',
        parameters: '按每个数值字段的第 25、75 百分位数计算 Q1、Q3。统计小于 Q1 − 1.5 × IQR 或大于 Q3 + 1.5 × IQR 的单元格。仅含一种有效值的字段计为常量。',
        usage: '适合导入后核对数据规模，确定应优先检查的字段和记录。',
        caution: '同一行可同时缺失、重复或含潜在异常。各项不可相加推算问题行数。概览始终使用全字段和固定的 IQR 倍数。',
        code: numericCsv(o.filename) + typedColumns(o) + `def outlier_count(name):
    y, _ = scaled(valid(name))
    q1, q3 = np.quantile(y, [0.25, 0.75])
    margin = 1.5 * (q3 - q1)
    return ((y < q1 - margin) | (y > q3 + margin)).sum()

mask = df.eq("")
print("行数和字段数", df.shape)
print("缺失单元格", mask.to_numpy().sum(), "缺失率", mask.to_numpy().mean())
print("含缺失值的行", mask.any(axis=1).sum())
print("完全重复行", df.duplicated(keep=False).sum())
print("潜在异常值", sum(outlier_count(c) for c in numeric))
print("常量字段", sum(valid(c).nunique() == 1 for c in df))`,
      }
    case 'missing':
      return {
        title: '缺失值统计与分布',
        principle: '逐列检查去除首尾空白后为空串的单元格。柱状图比较字段缺失情况，热力图展示连续数据行中各字段的缺失比例。',
        formula: '有效值数 = 总行数 − 缺失数，字段缺失率 = 缺失数 / 总行数，区间缺失率 = 区间内该字段缺失数 / 区间实际行数',
        parameters: '按 CSV 中的记录顺序，每 ⌈总行数 / 50⌉ 行合并为一个区间，最多 50 段。末段使用实际行数。',
        usage: '适合区分零星漏填、整列缺失和某一批记录集中缺失。',
        caution: 'NA、null 和 0 均按有效值处理。聚合后每格代表一个区间，定位具体记录时请核对原始预览。',
        code: loadCsv(o.filename) + `mask = df.eq("")
print(pd.DataFrame({"缺失": mask.sum(), "缺失率": mask.mean(), "有效": (~mask).sum()}))
block = (len(df) + 49) // 50
heatmap = mask.groupby(df.index // block).mean()
print("每段行数", block, "各区间缺失率", heatmap)`,
      }
    case 'duplicates':
      return {
        title: o.fields.length ? '字段组合重复检测' : '完全重复行检测',
        principle: '比较所选字段去除首尾空白后的文本组合。相同组合出现多次时，重复记录数包含该组所有成员，冗余数排除每组首条。',
        formula: '对大小 nᵢ ≥ 2 的组，重复记录数 D = Σnᵢ，冗余数 R = Σ(nᵢ − 1)。两项比例分别为 D / 总行数、R / 总行数。',
        parameters: `${o.fields.length ? '按字段组合「' + o.fields.join('、') + '」比较。' : '比较全部字段。'}区分大小写，空值彼此相同，1 与 1.0 按不同文本处理。`,
        usage: '适合查找重复导入的记录，或核对样本编号与采样时间等字段组合的唯一性。',
        caution: '同一组合的其他字段可能不同，重复测量也可能有意保留。冗余数仅表示假设每组保留一条时可减少的行数。',
        code: loadCsv(o.filename) + `keys = ${literal(o.fields)} or list(df.columns)
duplicate = df.duplicated(subset=keys, keep=False)
redundant = df.duplicated(subset=keys, keep="first")
print("重复数与比例", duplicate.sum(), duplicate.mean())
print("冗余数与比例", redundant.sum(), redundant.mean())
print("重复组数", duplicate.sum() - redundant.sum())
print("重复数据行号", (df.index[duplicate] + 1)[:50].tolist())`,
      }
    case 'outliers':
      return outliers(o)
    case 'fields': {
      const limit = Number.isFinite(o.varianceThreshold) && o.varianceThreshold >= 0 ? o.varianceThreshold : null
      return {
        title: '唯一值与字段变异性',
        principle: '排除缺失值后，数值按解析值去重，布尔值忽略大小写，其他字段按去除首尾空白后的文本去重。数值字段额外计算样本方差和样本标准差。',
        formula: '唯一值比例 = 不同有效值数 / 有效值数 n，s² = Σ(xᵢ − x̄)² / (n − 1)，s = √s²',
        parameters: `${limit === null ? '当前阈值无效，示例使用默认值。' : ''}仅含一种有效值的字段为常量。n ≥ 2 时，s² = 0 为零方差，0 < s² ≤ ${limit ?? 0.01} 为低方差。`,
        usage: '适合检查量表是否有区分度、传感器是否长期保持同一读数，或标识符是否唯一。',
        caution: '全缺失字段没有唯一值比例，单个有效值无法估计样本方差。方差受量纲影响，阈值应按具体测量单位设定。',
        code: numericCsv(o.filename) + typedColumns(o) + `limit = ${limit ?? 0.01}
for name in df:
    x = valid(name)
    n, u = len(x), x.nunique()
    print(name, "唯一值", u, "比例", u / n if n else None, "常量", u == 1)
    if name in numeric and n >= 2:
        y, scale = scaled(x)
        var = float((y - np.quantile(y, 0.5)).var(ddof=1))
        s2, s = var * scale * scale, var ** 0.5 * scale
        if not np.isfinite(s2) or (s2 == 0 and u > 1):
            s2 = None
        if not np.isfinite(s) or (s == 0 and u > 1):
            s = None
        print("样本方差", s2, "样本标准差", s,
              "零方差", s2 == 0, "低方差", s2 is not None and 0 < s2 <= limit)`,
      }
    }
    case 'time':
      return time(o)
  }
}
