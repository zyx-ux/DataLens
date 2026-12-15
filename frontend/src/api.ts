export type FieldType = 'integer' | 'number' | 'boolean' | 'datetime' | 'text' | 'unknown'

export interface DatasetItem {
  id: string
  filename: string
  size_bytes: number
  row_count: number
  column_count: number
  uploaded_at: string | null
}

export interface NumericStats {
  mean: number | null
  std: number | null
  min: number
  q1: number | null
  median: number | null
  q3: number | null
  max: number
}

export interface ColumnStats {
  name: string
  type: FieldType
  count: number
  missing: number
  unique: number
  top: string | null
  frequency: number | null
  numeric: NumericStats | null
}

export interface DatasetSummary extends DatasetItem {
  parent_id?: string | null
  source_id?: string | null
  missing_cells: number
  columns: ColumnStats[]
}

export type Step =
  | { op: 'missing'; field: string; method: 'delete' | 'constant' | 'mean' | 'median' | 'mode' |
      'forward' | 'backward' | 'linear'; value: string }
  | { op: 'scale'; field: string; method: 'zscore' | 'minmax' }
  | { op: 'encode'; field: string; method: 'onehot' | 'ordinal'; order: string[] }
  | { op: 'deduplicate'; fields: string[] }
  | ({ op: 'outliers'; action: 'mark' | 'delete' | 'clip' } & OutlierRequest)
  | { op: 'drop'; field: string }
  | { op: 'rename'; field: string; name: string }
  | { op: 'move'; field: string; position: number }
  | { op: 'convert'; field: string; target: Exclude<FieldType, 'unknown'> }
  | { op: 'filter'; field: string; kind: 'number' | 'category' | 'time'
      comparison: 'eq' | 'ne' | 'lt' | 'le' | 'gt' | 'ge'; value: string }

interface Counts { rows: number; columns: number; missing: number }
interface Change { step: Step; before: Counts; after: Counts; affected: number }
interface Sample { columns: string[]; rows: string[][] }
export interface ProcessingPreview {
  script: string
  before: Sample
  after: Sample
  changes: Change[]
  preview_hash: string
}
export interface Recipe { name: string; steps: Step[] }

export interface VersionRecord {
  id: string
  filename: string
  source_id: string
  parent_id: string
  parent_filename: string
  created_at: string
  changes: Change[]
  input_sha256: string
  output_sha256: string
}

export interface DatasetPage {
  page: number
  page_size: number
  total: number
  rows: string[][]
}

export interface FieldQuality extends Pick<ColumnStats, 'name' | 'type' | 'count' | 'missing' | 'unique'> {
  missing_rate: number
  unique_rate: number | null
  variance: number | null
  std: number | null
  constant: boolean
  zero_variance: boolean
  outlier_count: number
}

export interface HeatBin {
  start: number
  end: number
  missing: number[]
}

export interface QualityReport {
  row_count: number
  column_count: number
  missing_cells: number
  missing_rate: number
  missing_rows: number
  duplicate_rows: number
  redundant_rows: number
  outlier_count: number
  constant_fields: number
  fields: FieldQuality[]
  heatmap: HeatBin[]
}

export interface DuplicateReport {
  fields: string[]
  duplicate_rows: number
  duplicate_rate: number
  redundant_rows: number
  redundant_rate: number
  group_count: number
  preview: { row_number: number; first_row: number; group_size: number; values: string[] }[]
}

export interface OutlierRequest {
  field: string
  method: 'iqr' | 'zscore'
  threshold: number
}

export interface OutlierReport extends OutlierRequest {
  count: number
  outlier_count: number
  lower: number | null
  upper: number | null
  box: number[]
  preview: { row_number: number; value: number; direction: 'lower' | 'upper' }[]
}

export interface TimeRequest {
  field: string
  group_field: string | null
  interval_seconds: number
  page: number
  page_size: number
}

export interface TimeCounts {
  row_count: number
  valid_count: number
  invalid_count: number
  missing_count: number
  unique_count: number
  duplicate_rows: number
  redundant_rows: number
  off_grid_count: number
  missing_points: number
  gap_count: number
  max_gap: number
  analyzable_groups: number
}

export interface TimeGroup extends TimeCounts {
  group: string | null
  start: string | null
  end: string | null
  gaps: { start: string; end: string; length: number }[]
}

export interface TimeReport extends TimeRequest {
  group_count: number
  totals: TimeCounts
  groups: TimeGroup[]
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, init)
  } catch {
    throw new Error('无法连接到 DataLens 后端，请确认本地服务已启动。')
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null)
    if (error?.message) throw new Error(error.message)
    if (response.status === 422) throw new Error('参数无效，请检查字段和数值范围。')
    throw new Error(`请求失败（HTTP ${response.status}），请重试。`)
  }
  return response.json()
}

function post<T>(path: string, body: object, signal?: AbortSignal) {
  return request<T>(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
}

function qualityRequest<T>(id: string, analysis: string, body: object, signal?: AbortSignal) {
  return post<T>(`/datasets/${encodeURIComponent(id)}/quality/${analysis}`, body, signal)
}

export const api = {
  recipes: () => request<Recipe[]>('/recipes'),
  saveRecipe: (recipe: Recipe) => post<Recipe>('/recipes', recipe),
  process: (id: string, steps: Step[]) => post<ProcessingPreview>(`/datasets/${encodeURIComponent(id)}/preview`, { steps }),
  save: (id: string, steps: Step[], filename: string, preview_hash: string) =>
    post<DatasetSummary>(`/datasets/${encodeURIComponent(id)}/versions`, { steps, filename, preview_hash }),
  history: (id: string) => request<VersionRecord[]>(`/datasets/${encodeURIComponent(id)}/versions`),
  config: () => request<{ max_upload_bytes: number }>('/config'),
  list: () => request<DatasetItem[]>('/datasets'),
  summary: (id: string) => request<DatasetSummary>(`/datasets/${encodeURIComponent(id)}`),
  rows: (id: string, page: number, pageSize: number) =>
    request<DatasetPage>(`/datasets/${encodeURIComponent(id)}/rows?page=${page}&page_size=${pageSize}`),
  quality: (id: string, signal?: AbortSignal) =>
    request<QualityReport>(`/datasets/${encodeURIComponent(id)}/quality`, { signal }),
  duplicates: (id: string, fields: string[], signal?: AbortSignal) =>
    qualityRequest<DuplicateReport>(id, 'duplicates', { fields }, signal),
  outliers: (id: string, params: OutlierRequest, signal?: AbortSignal) =>
    qualityRequest<OutlierReport>(id, 'outliers', params, signal),
  time: (id: string, params: TimeRequest, signal?: AbortSignal) =>
    qualityRequest<TimeReport>(id, 'time', params, signal),
  upload: (file: File) =>
    request<DatasetSummary>(`/datasets?${new URLSearchParams({ filename: file.name })}`, {
      method: 'POST',
      headers: { 'Content-Type': 'text/csv' },
      body: file,
    }),
}
