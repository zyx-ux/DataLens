import { afterEach, describe, expect, it, vi } from 'vitest'
import { effectScope, h, nextTick, reactive, ref } from 'vue'
import { renderToString } from 'vue/server-renderer'
import type { FieldQuality, QualityReport } from '../api'
import { fieldFlag, heatCells, outlierDefaults, percent, selectFields, useAnalysis } from './quality'
import QualityOverview from './QualityOverview.vue'
import FieldAnalysis from './FieldAnalysis.vue'
import MissingAnalysis from './MissingAnalysis.vue'

const sensor: FieldQuality = {
  name: 'sensor', type: 'number', count: 3, missing: 0, missing_rate: 0,
  unique: 3, unique_rate: 1, variance: 0.01, std: 0.1, constant: false,
  zero_variance: false, outlier_count: 0,
}
const empty: FieldQuality = {
  ...sensor, name: 'empty', type: 'unknown', count: 0, missing: 3, missing_rate: 1,
  unique: 0, unique_rate: null, variance: null, std: null,
}
const constant: FieldQuality = {
  ...sensor, name: 'stable', count: 2, missing: 1, missing_rate: 1 / 3,
  unique: 1, unique_rate: 0.5, variance: 0, std: 0, constant: true, zero_variance: true,
}
const fields = [sensor, empty, constant]
const report: QualityReport = {
  fields, row_count: 3, column_count: 3, missing_cells: 4, missing_rows: 3,
  missing_rate: 4 / 9, duplicate_rows: 0, redundant_rows: 0, outlier_count: 0, constant_fields: 1,
  heatmap: [
    { start: 1, end: 1, missing: [0, 1, 0] },
    { start: 2, end: 2, missing: [0, 1, 0] },
    { start: 3, end: 3, missing: [0, 1, 1] },
  ],
}

describe('quality tables, charts and thresholds', () => {
  it('keeps original heatmap column indices after sorting, filtering and searching', () => {
    const sorted = selectFields(fields, '', 'missing', 'missing', true)
    expect(sorted.map(f => f.index)).toEqual([1, 2])
    expect(selectFields(fields, ' STa ', 'all', 'name', false).map(f => f.index)).toEqual([2])
    expect(selectFields(fields, '', 'all', 'count', true).map(f => f.index)).toEqual([0, 2, 1])
    expect(selectFields(fields, '', 'empty', 'missing_rate', false).map(f => f.index)).toEqual([1])
    expect(selectFields(fields, '', 'complete', 'name', true).map(f => f.index)).toEqual([0])
    expect(heatCells([
      { start: 1, end: 2, missing: [0, 2, 1] },
      { start: 3, end: 3, missing: [0, 1, 0] },
    ], sorted)).toEqual([[0, 0, 1], [1, 0, 1], [0, 1, 0.5], [1, 1, 0]])
    expect(fields.map(f => f.name)).toEqual(['sensor', 'empty', 'stable'])
  })

  it('distinguishes undefined, true zero and tiny rates', () => {
    expect([null, 0, 1 / 500000, 4 / 9, 0.999999, 1].map(percent))
      .toEqual(['—', '0%', '<0.01%', '44.44%', '>99.99%', '100%'])
  })

  it('distinguishes low, zero, unavailable and nonnumeric variance', () => {
    expect(fieldFlag(sensor, 0.01)).toBe('低方差')
    expect(fieldFlag(sensor, 0.009)).toBe('')
    expect(fieldFlag(empty, 0.01)).toBe('全缺失')
    expect(fieldFlag(constant, 0)).toBe('零方差')
    expect(fieldFlag({ ...constant, type: 'text', zero_variance: false, variance: null }, 1)).toBe('常量')
  })

  it('updates both method and threshold from the new selection in a single change', async () => {
    vi.useFakeTimers()
    const options = reactive({ field: 'sensor', ...outlierDefaults('iqr') })
    const send = vi.fn(async (params: typeof options) => params)
    const scope = effectScope()
    scope.run(() => useAnalysis(() => ({ ...options }), send, 200))
    await vi.advanceTimersByTimeAsync(200)
    options.threshold = 1.2
    Object.assign(options, outlierDefaults('zscore'))
    await nextTick()
    await vi.advanceTimersByTimeAsync(200)
    Object.assign(options, outlierDefaults('iqr'))
    await nextTick()
    await vi.advanceTimersByTimeAsync(200)
    expect(send.mock.calls.map(([p]) => [p.method, p.threshold])).toEqual([
      ['iqr', 1.5], ['zscore', 3], ['iqr', 1.5],
    ])
    scope.stop()
  })

  it('renders overview rates, accessibility labels and per-field states from the report', async () => {
    const overview = await renderToString(h(QualityOverview, { report }))
    expect(overview).toContain('44.44%')
    expect(overview).toContain('empty 100%，stable 33.33%，sensor 0%')
    const missing = await renderToString(h(MissingAnalysis, { report }))
    expect(missing).toContain('aria-sort="descending"')
    expect(missing).toContain('33.33%')
    const diagnostic = await renderToString(h(FieldAnalysis, { fields, modelValue: 0.01 }))
    for (const flag of ['低方差', '零方差', '全缺失']) expect(diagnostic).toContain('>' + flag + '<')
  })
})

afterEach(() => vi.useRealTimers())

describe('reactive analysis requests', () => {
  it('discards stale results, stops on invalid inputs and cancels on unmount', async () => {
    vi.useFakeTimers()
    const key = ref<string | null>('a')
    const pending: { signal: AbortSignal; resolve: (value: string) => void }[] = []
    const scope = effectScope()
    const state = scope.run(() => useAnalysis(() => key.value,
      (_, signal) => new Promise<string>(resolve => pending.push({ signal, resolve })), 200))!
    await vi.advanceTimersByTimeAsync(200)
    key.value = 'b'
    await nextTick()
    expect(pending[0].signal.aborted).toBe(true)
    await vi.advanceTimersByTimeAsync(200)
    pending[1].resolve('b')
    await nextTick()
    pending[0].resolve('a')
    await nextTick()
    expect(state.result.value).toBe('b')
    key.value = null
    await nextTick()
    expect(state.result.value).toBeUndefined()
    expect(state.loading.value).toBe(false)
    key.value = 'c'
    await nextTick()
    await vi.advanceTimersByTimeAsync(200)
    scope.stop()
    expect(pending[2].signal.aborted).toBe(true)
  })

  it('retries the active request after an error', async () => {
    vi.useFakeTimers()
    const run = vi.fn().mockRejectedValueOnce(new Error('无法读取')).mockResolvedValueOnce('ok')
    const scope = effectScope()
    const state = scope.run(() => useAnalysis(() => 'sample', run))!
    await vi.runAllTimersAsync()
    expect(state.error.value).toBe('无法读取')
    state.reload()
    await nextTick()
    await vi.runAllTimersAsync()
    expect(state.error.value).toBe('')
    expect(state.result.value).toBe('ok')
    scope.stop()
  })
})
