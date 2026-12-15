import { computed, ref, shallowRef, watch } from 'vue'
import type { FieldQuality, HeatBin, OutlierRequest } from '../api'
import { formatNumber } from '../format'

export function percent(rate: number | null): string {
  if (rate === null) return '—'
  if (rate > 0 && rate < 0.0001) return '<0.01%'
  if (rate < 1 && rate > 0.9999) return '>99.99%'
  return `${formatNumber(Math.round(rate * 10_000) / 100)}%`
}

export function isNumeric(field: FieldQuality) {
  return field.type === 'integer' || field.type === 'number'
}

export function outlierDefaults(method: OutlierRequest['method']) {
  return { method, threshold: method === 'zscore' ? 3 : 1.5 }
}

export function fieldFlag(field: FieldQuality, threshold: number) {
  if (!field.count) return '全缺失'
  if (field.zero_variance) return '零方差'
  if (field.constant) return '常量'
  if (field.variance !== null && field.variance > 0 && field.variance <= threshold) return '低方差'
  return ''
}

export type SortKey = 'name' | 'missing' | 'missing_rate' | 'count'
export type MissingFilter = 'all' | 'missing' | 'complete' | 'empty'

export function selectFields(fields: FieldQuality[], search: string, filter: MissingFilter, sort: SortKey, desc: boolean) {
  const term = search.trim().toLowerCase()
  return fields
    .map((field, index) => ({ ...field, index }))
    .filter(f => f.name.toLowerCase().includes(term) && (
      filter === 'all' || (filter === 'missing' && f.missing > 0) ||
      (filter === 'complete' && !f.missing) || (filter === 'empty' && !f.count)
    ))
    .sort((a, b) => (desc ? -1 : 1) * (sort === 'name'
      ? a.name.localeCompare(b.name, 'zh-CN') : a[sort] - b[sort]))
}

export function heatCells(bins: HeatBin[], fields: { index: number }[]) {
  return fields.flatMap((field, y) => bins.map((bin, x) =>
    [x, y, bin.missing[field.index] / (bin.end - bin.start + 1)]))
}

// Stop outdated requests from displaying results for a different set of controls.
export function useAnalysis<P, R>(
  parameters: () => P | null, run: (params: P, signal: AbortSignal) => Promise<R>, delay = 0,
) {
  const result = shallowRef<R>()
  const loading = ref(false)
  const error = ref('')
  const attempt = ref(0)
  const params = computed(parameters)
  watch([params, attempt], ([value], _, cleanup) => {
    error.value = ''
    result.value = undefined
    loading.value = value !== null
    if (value === null) return
    const controller = new AbortController()
    const { signal } = controller
    const timer = setTimeout(async () => {
      try {
        const response = await run(value, signal)
        if (!signal.aborted) result.value = response
      } catch (cause) {
        if (!signal.aborted) error.value = cause instanceof Error ? cause.message : '请求失败，请重试。'
      } finally {
        if (!signal.aborted) loading.value = false
      }
    }, delay)
    cleanup(() => {
      clearTimeout(timer)
      controller.abort()
    })
  }, { immediate: true })
  return { result, loading, error, reload: () => attempt.value++ }
}
