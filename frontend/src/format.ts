import type { FieldType } from './api'

export const fieldLabels: Record<FieldType, string> = {
  integer: '整数',
  number: '小数',
  boolean: '布尔',
  datetime: '日期时间',
  text: '文本',
  unknown: '空列',
}

const numbers = new Intl.NumberFormat('zh-CN', { maximumFractionDigits: 4 })
const scientific = new Intl.NumberFormat('zh-CN', {
  notation: 'scientific',
  maximumFractionDigits: 4,
})

export function formatNumber(value: number | null): string {
  if (value === null) return '—'
  const magnitude = Math.abs(value)
  return magnitude >= 1e12 || (magnitude > 0 && magnitude < 0.0001)
    ? scientific.format(value)
    : numbers.format(value)
}

export function formatBytes(bytes: number): string {
  if (bytes >= 1024 ** 2) return `${formatNumber(Math.round(bytes / 1024 ** 2 * 10) / 10)} MiB`
  if (bytes >= 1024) return `${formatNumber(Math.round(bytes / 1024 * 10) / 10)} KiB`
  return `${bytes} B`
}

export function missingRate(missing: number, rows: number, columns: number): string {
  const cells = rows * columns
  return cells ? `${(missing / cells * 100).toFixed(1)}%` : '0.0%'
}
