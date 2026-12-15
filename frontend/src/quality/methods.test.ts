import { describe, expect, it } from 'vitest'
import { getMethod, type MethodOptions, type QualityTab } from './methods'

const options: MethodOptions = {
  filename: '记录.csv',
  fields: [],
  field: '读数',
  method: 'iqr',
  threshold: 2.25,
  varianceThreshold: 0.025,
  timeField: '时刻',
  groupField: '设备',
  intervalSeconds: 900,
  numericFields: ['读数', '温度'],
  booleanFields: ['有效'],
}

describe('quality method explanations and Python examples', () => {
  const tabs: QualityTab[] = ['overview', 'missing', 'duplicates', 'outliers', 'fields', 'time']

  it.each(tabs)('explains %s and preserves literal NA and quoted cells', (tab) => {
    const method = getMethod(tab, options)
    for (const item of Object.values(method)) expect(item.trim().length).toBeGreaterThan(0)
    expect(method.code).toContain('open("记录.csv", encoding="utf-8-sig", newline="")')
    expect(method.code).toContain('csv.reader(')
    expect(method.code).toContain('col.str.strip()')
  })

  it('keeps the overview independent of the selected outlier method', () => {
    const { code } = getMethod('overview', { ...options, method: 'zscore', threshold: 4 })
    expect(code).toContain('numeric = ["读数","温度"]')
    expect(code).toContain('boolean = ["有效"]')
    expect(code).toContain('1.5 * (q3 - q1)')
    expect(code).toContain('df.duplicated(keep=False)')
  })

  it('matches the heatmap row block size and computes rates', () => {
    const { code } = getMethod('missing', options)
    expect(code).toContain('(len(df) + 49) // 50')
    expect(code).toContain('mask.groupby(df.index // block).mean()')
  })

  it('quotes filename and multiline header text without introducing Python statements', () => {
    const field = '编号"\\\nprint(42)\u202e'
    const { code } = getMethod('duplicates', { ...options, fields: [field, '时刻'], filename: 'A"B.csv' })
    expect(code).toContain('open("A\\"B.csv"')
    expect(code).toContain('keys = ["编号\\"\\\\\\nprint(42)\\u202e","时刻"]')
    expect(code).not.toContain('\nprint(42)')
    expect(code).toContain('keep=False')
    expect(code).toContain('keep="first"')
    expect(getMethod('duplicates', options).code).toContain('keys = [] or list(df.columns)')
  })

  it('switches the selected field, population Z-Score and IQR formulas', () => {
    const iqr = getMethod('outliers', options)
    expect(iqr.code).toContain('field = "读数"')
    expect(iqr.code).toContain('threshold = 2.25')
    expect(iqr.formula).toContain('IQR')
    expect(iqr.code).not.toContain('ddof=0')
    const z = getMethod('outliers', { ...options, method: 'zscore', field: '温度', threshold: 3.5 })
    expect(z.title).toContain('Z-Score')
    expect(z.code).toContain('field = "温度"')
    expect(z.code).toContain('threshold = 3.5')
    expect(z.code).toContain('std(ddof=0)')
    expect(getMethod('outliers', { ...options, field: '' }).parameters).toContain('请先选择')
  })

  it('uses sample variance and the selected threshold, excluding zero', () => {
    const { code } = getMethod('fields', options)
    expect(code).toContain('m > 1e150 or 0 < m < 1e-130')
    expect(code).toContain('var(ddof=1)')
    expect(code).toContain('limit = 0.025')
    expect(code).toContain('0 < s2 <= limit')
  })

  it('matches backend numeric conversion for integers beyond the uint64 range', () => {
    for (const tab of ['overview', 'fields'] as const) {
      expect(getMethod(tab, options).code).toContain('pd.to_numeric(x, errors="coerce")')
    }
    expect(getMethod('outliers', options).code)
      .toContain('pd.to_numeric(df.loc[df[field] != "", field], errors="coerce")')
  })

  it('labels the example defaults when numeric inputs are temporarily invalid', () => {
    const input = { ...options, threshold: NaN, varianceThreshold: Infinity, intervalSeconds: 0 }
    for (const tab of ['outliers', 'fields', 'time'] as const) {
      const { code, parameters } = getMethod(tab, input)
      expect(parameters).toContain('无效')
      expect(code).not.toMatch(/NaN|Infinity|seconds=0\)/)
    }
    expect(getMethod('fields', { ...options, varianceThreshold: 0 }).code).toContain('limit = 0\n')
  })

  it('uses optional grouping and fixed UTC intervals without materializing the time grid', () => {
    const { code } = getMethod('time', options)
    expect(code).toContain('field = "时刻"')
    expect(code).toContain('group = "设备"')
    expect(code).toContain('timedelta(seconds=900)')
    expect(code).toContain('astimezone(UTC)')
    expect(code).not.toContain('date_range')
    expect(getMethod('time', { ...options, groupField: null }).code).toContain('group = None')
    expect(getMethod('time', { ...options, timeField: '' }).parameters).toContain('请先选择')
  })
})
