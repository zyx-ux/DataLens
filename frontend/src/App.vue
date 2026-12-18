<script setup lang="ts">
import { ElConfigProvider, ElPagination } from 'element-plus'
import zhCn from 'element-plus/es/locale/lang/zh-cn'
import {
  AlertCircle, BarChart3, ChartNoAxesColumnIncreasing, ChevronDown, ChevronRight, Columns3,
  Database, FileSpreadsheet, HardDrive, Layers3, Menu, Plus, Rows3, ShieldCheck, SlidersHorizontal, Table2, Upload,
} from '@lucide/vue'
import { computed, defineAsyncComponent, onMounted, ref } from 'vue'
import { version } from '../package.json'
import { api, type Capacity, type DatasetItem, type DatasetPage, type DatasetSummary } from './api'
import UploadDialog from './components/UploadDialog.vue'
import { fieldLabels, formatBytes, formatNumber, missingRate } from './format'

const MissingChart = defineAsyncComponent(() => import('./components/MissingChart.vue'))
const QualityPanel = defineAsyncComponent(() => import('./quality/QualityPanel.vue'))
const ProcessingPanel = defineAsyncComponent(() => import('./processing/ProcessingPanel.vue'))
type Panel = 'preview' | 'statistics' | 'quality' | 'processing'
const datasets = ref<DatasetItem[]>([])
const activeId = ref('')
const summary = ref<DatasetSummary>()
const rows = ref<DatasetPage>()
const page = ref(1)
const pageSize = ref(10)
const panel = ref<Panel>('preview')
const uploadOpen = ref(false)
const sidebarOpen = ref(false)
const capacity = ref<Capacity>()
const loading = ref(true)
const initializing = ref(false)
const connected = ref(false)
const workspaceError = ref('')
const rowsError = ref('')
const rowsLoading = ref(false)
let selectionRequest = 0
let previewRequest = 0

const metrics = computed(() => {
  const dataset = summary.value
  if (!dataset) return []
  return [
    { name: '数据行数', value: formatNumber(dataset.row_count), icon: Rows3, color: 'mint' },
    { name: '字段数量', value: formatNumber(dataset.column_count), icon: Columns3, color: 'blue' },
    {
      name: '缺失值', value: formatNumber(dataset.missing_cells), icon: AlertCircle, color: 'amber',
      note: missingRate(dataset.missing_cells, dataset.row_count, dataset.column_count),
    },
    { name: '文件大小', value: formatBytes(dataset.size_bytes), icon: HardDrive, color: 'violet' },
  ]
})

const numericColumns = computed(() => summary.value?.columns.filter((column) => column.numeric) ?? [])
const otherColumns = computed(() => summary.value?.columns.filter((column) => !column.numeric) ?? [])
const rowStart = computed(() => rows.value?.rows.length
  ? (rows.value.page - 1) * rows.value.page_size + 1 : 0)
const rowEnd = computed(() => rows.value?.rows.length ? rowStart.value + rows.value.rows.length - 1 : 0)

function message(cause: unknown) {
  return cause instanceof Error ? cause.message : '请求失败，请重试。'
}

async function loadRows() {
  const request = ++previewRequest
  rowsLoading.value = true
  rowsError.value = ''
  try {
    const result = await api.rows(activeId.value, page.value, pageSize.value, 512)
    if (request === previewRequest) rows.value = result
  } catch (cause) {
    if (request === previewRequest) rowsError.value = message(cause)
  } finally {
    if (request === previewRequest) rowsLoading.value = false
  }
}

async function selectDataset(id: string, knownSummary?: DatasetSummary) {
  const request = ++selectionRequest
  ++previewRequest
  activeId.value = id
  sidebarOpen.value = false
  page.value = 1
  if (panel.value !== 'quality' && panel.value !== 'processing') panel.value = 'preview'
  rows.value = undefined
  summary.value = undefined
  workspaceError.value = ''
  loading.value = true
  try {
    const result = knownSummary ?? await api.summary(id)
    if (request !== selectionRequest) return
    summary.value = result
    await loadRows()
  } catch (cause) {
    if (request === selectionRequest) workspaceError.value = message(cause)
  } finally {
    if (request === selectionRequest) loading.value = false
  }
}

async function initialize() {
  if (initializing.value) return
  initializing.value = true
  loading.value = true
  workspaceError.value = ''
  try {
    const [items, config] = await Promise.all([api.list(), api.config()])
    datasets.value = items
    capacity.value = config
    connected.value = true
    const first = items[0]
    if (first) await selectDataset(first.id)
  } catch (cause) {
    connected.value = false
    workspaceError.value = message(cause)
  } finally {
    initializing.value = false
    loading.value = false
  }
}

function changePage(nextPage: number) {
  if (nextPage === page.value) return
  page.value = nextPage
  void loadRows()
}

function changePageSize(event: Event) {
  pageSize.value = Number((event.target as HTMLSelectElement).value)
  page.value = 1
  void loadRows()
}

function setPanel(nextPanel: Panel) {
  panel.value = nextPanel
  sidebarOpen.value = false
}

function onUploaded(dataset: DatasetSummary) {
  connected.value = true
  datasets.value = [dataset, ...datasets.value]
  void selectDataset(dataset.id, dataset)
}

onMounted(initialize)
</script>

<template>
  <ElConfigProvider :locale="zhCn">
    <div class="shell">
      <button
        v-if="sidebarOpen" class="sidebar-overlay" aria-label="关闭侧栏" @click="sidebarOpen = false"
      ></button>
      <aside class="sidebar" :class="{ 'sidebar-open': sidebarOpen }" aria-label="工作区导航">
        <div class="brand">
          <span class="brand-mark"><ChartNoAxesColumnIncreasing :size="21" :stroke-width="2.6" aria-hidden="true" /></span>
          <span class="brand-name">DataLens</span>
        </div>

        <div class="sidebar-content">
          <p class="group-label">工作区</p>
          <nav class="nav-group" aria-label="分析视图">
            <button type="button" class="nav-item" :class="{ active: panel === 'preview' }"
              :aria-current="panel === 'preview' ? 'page' : undefined" @click="setPanel('preview')">
              <Table2 :size="17" aria-hidden="true" /> <span>数据预览</span>
            </button>
            <button type="button" class="nav-item" :class="{ active: panel === 'statistics' }"
              :aria-current="panel === 'statistics' ? 'page' : undefined" @click="setPanel('statistics')">
              <BarChart3 :size="17" aria-hidden="true" /> <span>描述性统计</span>
            </button>
            <button type="button" class="nav-item" :class="{ active: panel === 'quality' }"
              :aria-current="panel === 'quality' ? 'page' : undefined" @click="setPanel('quality')">
              <ShieldCheck :size="17" aria-hidden="true" /> <span>数据质量</span>
            </button>
            <button type="button" class="nav-item" :class="{ active: panel === 'processing' }"
              :aria-current="panel === 'processing' ? 'page' : undefined" @click="setPanel('processing')">
              <SlidersHorizontal :size="17" aria-hidden="true" /> <span>数据预处理</span>
            </button>
          </nav>

          <div class="dataset-group-heading">
            <p class="group-label">数据集</p>
            <button type="button" class="icon-button sidebar-add" aria-label="添加数据集"
              :disabled="initializing" @click="uploadOpen = true">
              <Plus :size="17" aria-hidden="true" />
            </button>
          </div>
          <nav class="nav-group dataset-list" aria-label="数据集">
            <button
              v-for="dataset in datasets"
              :key="dataset.id"
              type="button"
              class="dataset-link"
              :class="{ selected: dataset.id === activeId }"
              :aria-current="dataset.id === activeId ? 'true' : undefined"
              :disabled="initializing"
              :title="dataset.filename"
              @click="dataset.id !== activeId && selectDataset(dataset.id)"
            >
              <FileSpreadsheet :size="16" aria-hidden="true" />
              <span>{{ dataset.filename }}</span>
            </button>
          </nav>
        </div>
        <div class="sidebar-footer">
          <span class="workspace-icon"><Database :size="16" aria-hidden="true" /></span>
          <div><strong>本地工作区</strong><span>DataLens v{{ version }}</span></div>
          <span v-if="connected" class="online-dot" role="img" aria-label="后端已连接"></span>
        </div>
      </aside>

      <div class="workspace">
        <header class="topbar">
          <div class="breadcrumb">
            <button type="button" class="icon-button mobile-menu" aria-label="显示导航"
              :aria-expanded="sidebarOpen" @click="sidebarOpen = !sidebarOpen">
              <Menu :size="21" aria-hidden="true" />
            </button>
            <Layers3 :size="17" aria-hidden="true" class="breadcrumb-icon" />
            <span>工作区</span><ChevronRight :size="14" aria-hidden="true" />
            <strong>{{ panel === 'quality' ? '数据质量' : panel === 'processing' ? '数据预处理' : '数据分析' }}</strong>
          </div>
          <button type="button" class="primary-button" :disabled="initializing" @click="uploadOpen = true">
            <Upload :size="16" aria-hidden="true" /> 上传 CSV
          </button>
        </header>

        <main class="content">
          <section v-if="panel === 'statistics' || panel === 'preview'" class="intro">
            <h1>数据分析工作台</h1>
            <p>预览、理解并探索你的科研数据。</p>
          </section>

          <div v-if="workspaceError" class="card feedback-card" role="alert">
            <AlertCircle :size="24" aria-hidden="true" />
            <p>{{ workspaceError }}</p>
            <button type="button" class="secondary-button" @click="initialize">重新连接</button>
          </div>
          <div v-else-if="!summary" class="card feedback-card" role="status">
            {{ loading ? '正在读取工作区…' : '上传 CSV 开始分析。' }}
          </div>

          <QualityPanel v-if="summary && panel === 'quality'" :key="summary.id" :dataset="summary" />
          <ProcessingPanel v-else-if="summary && panel === 'processing'" :key="summary.id"
            :dataset="summary" :page="rows" :capacity="capacity" @saved="onUploaded" @select="selectDataset" />
          <template v-else-if="summary">
            <section class="dataset-heading" aria-label="当前数据集">
              <span class="dataset-icon"><FileSpreadsheet :size="24" :stroke-width="1.85" aria-hidden="true" /></span>
              <div class="dataset-heading-text">
                <p>当前数据集</p>
                <h2 :title="summary.filename">{{ summary.filename }}</h2>
              </div>
              <span v-if="summary.id === 'sample'" class="sample-badge">示例数据</span>
            </section>

            <div class="metrics">
              <section v-for="metric in metrics" :key="metric.name" class="card metric">
                <span class="metric-icon" :class="metric.color">
                  <component :is="metric.icon" :size="19" :stroke-width="1.8" aria-hidden="true" />
                </span>
                <div class="metric-body">
                  <h3>{{ metric.name }}</h3>
                  <div class="metric-value">{{ metric.value }}<small v-if="metric.note">{{ metric.note }}</small></div>
                </div>
              </section>
            </div>

            <div class="analysis-layout">
              <section class="card data-panel" aria-label="数据分析结果">
                <div class="panel-nav" aria-label="切换分析结果">
                  <button type="button" :aria-pressed="panel === 'preview'" @click="setPanel('preview')">
                    <Table2 :size="16" aria-hidden="true" /> 数据预览
                  </button>
                  <button type="button" :aria-pressed="panel === 'statistics'" @click="setPanel('statistics')">
                    <BarChart3 :size="16" aria-hidden="true" /> 描述性统计
                  </button>
                </div>

                <div v-if="panel === 'preview'" class="preview-view" :aria-busy="rowsLoading">
                  <div v-if="rowsError" class="feedback-card" role="alert">
                    <p>{{ rowsError }}</p>
                    <button type="button" class="secondary-button" @click="loadRows">重新加载</button>
                  </div>
                  <template v-else>
                    <p v-if="rows?.truncated_cells" class="feedback-card">
                      当前页的长单元格只显示前 512 个字符，可导出 CSV 查看完整内容。
                    </p>
                    <div class="table-scroll" tabindex="0" role="region" aria-label="数据预览表格">
                      <table class="data-table">
                        <thead>
                          <tr>
                            <th scope="col" class="row-number">#</th>
                            <th v-for="column in summary.columns" :key="column.name" scope="col" :title="column.name">
                              {{ column.name }}
                            </th>
                          </tr>
                        </thead>
                        <tbody>
                          <tr v-for="(row, index) in rows?.rows" :key="rowStart + index">
                            <th scope="row" class="row-number">{{ rowStart + index }}</th>
                            <td v-for="(value, columnIndex) in row" :key="columnIndex" :title="value">
                              <span v-if="value.trim()">{{ value }}</span>
                              <span v-else class="missing" aria-label="缺失">—</span>
                            </td>
                          </tr>
                          <tr v-if="!rows?.rows.length">
                            <td class="empty-table" :colspan="summary.column_count + 1" role="status">
                              {{ rowsLoading ? '正在读取预览…' : '此页没有记录。' }}
                            </td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                    <div class="table-footer">
                      <span aria-live="polite">{{ formatNumber(rowStart) }}–{{ formatNumber(rowEnd) }} / {{ formatNumber(summary.row_count) }} 行</span>
                      <div class="table-controls">
                        <label class="page-size">
                          <select :value="pageSize" aria-label="每页行数" @change="changePageSize">
                            <option :value="10">10 行/页</option>
                            <option :value="20">20 行/页</option>
                            <option :value="50">50 行/页</option>
                            <option :value="100">100 行/页</option>
                          </select>
                          <ChevronDown :size="14" aria-hidden="true" />
                        </label>
                        <ElPagination
                          :current-page="page" :page-size="pageSize" :total="summary.row_count"
                          :pager-count="5" :disabled="rowsLoading"
                          layout="prev, pager, next"
                          background size="small" @current-change="changePage"
                        />
                      </div>
                    </div>
                  </template>
                </div>

                <div v-else class="stats-view">
                  <p class="stats-note">去除首尾空白后为空即缺失。唯一值数和最高频值均排除缺失值。数值统计使用双精度，可能损失有效位的列按文本处理。标准差为样本标准差（分母 n − 1），分位数采用线性插值。无法计算时显示“—”。</p>
                  <div v-if="numericColumns.length" class="stat-section">
                    <h3>数值字段</h3>
                    <div class="table-scroll" tabindex="0" role="region" aria-label="数值字段描述性统计">
                      <table class="data-table stats-table">
                        <thead><tr>
                          <th scope="col">字段</th><th scope="col">有效值</th><th scope="col">缺失</th>
                          <th scope="col">唯一值</th><th scope="col">均值</th><th scope="col">标准差</th>
                          <th scope="col">最小值</th><th scope="col">Q1</th><th scope="col">中位数</th>
                          <th scope="col">Q3</th><th scope="col">最大值</th>
                        </tr></thead>
                        <tbody><tr v-for="column in numericColumns" :key="column.name">
                          <th scope="row" :title="column.name">{{ column.name }}</th>
                          <td>{{ formatNumber(column.count) }}</td><td>{{ formatNumber(column.missing) }}</td>
                          <td>{{ formatNumber(column.unique) }}</td>
                          <td>{{ formatNumber(column.numeric!.mean) }}</td><td>{{ formatNumber(column.numeric!.std) }}</td>
                          <td>{{ formatNumber(column.numeric!.min) }}</td><td>{{ formatNumber(column.numeric!.q1) }}</td>
                          <td>{{ formatNumber(column.numeric!.median) }}</td><td>{{ formatNumber(column.numeric!.q3) }}</td>
                          <td>{{ formatNumber(column.numeric!.max) }}</td>
                        </tr></tbody>
                      </table>
                    </div>
                  </div>
                  <div v-if="otherColumns.length" class="stat-section">
                    <h3>其他字段</h3>
                    <div class="table-scroll" tabindex="0" role="region" aria-label="其他字段描述性统计">
                      <table class="data-table stats-table">
                        <thead><tr>
                          <th scope="col">字段</th><th scope="col">有效值</th><th scope="col">缺失</th>
                          <th scope="col">唯一值</th><th scope="col">最高频值</th><th scope="col">出现次数</th>
                        </tr></thead>
                        <tbody><tr v-for="column in otherColumns" :key="column.name">
                          <th scope="row" :title="column.name">{{ column.name }}</th>
                          <td>{{ formatNumber(column.count) }}</td><td>{{ formatNumber(column.missing) }}</td>
                          <td>{{ formatNumber(column.unique) }}</td>
                          <td :title="column.top ?? undefined">{{ column.top ?? '—' }}</td>
                          <td>{{ formatNumber(column.frequency) }}</td>
                        </tr></tbody>
                      </table>
                    </div>
                  </div>
                </div>
              </section>

              <div class="analysis-aside">
                <section class="card side-card schema-card" aria-labelledby="schema-title">
                  <div class="side-card-heading">
                    <h2 id="schema-title">字段类型</h2>
                    <span class="side-meta">{{ formatNumber(summary.column_count) }} 个字段</span>
                  </div>
                  <ul class="schema-list">
                    <li v-for="column in summary.columns" :key="column.name">
                      <span class="field-symbol" :class="column.type" aria-hidden="true">
                        {{ column.type === 'text' ? 'Aa' : column.type === 'datetime' ? 'D' : column.type === 'boolean' ? 'T/F' : column.type === 'unknown' ? '–' : '#' }}
                      </span>
                      <span class="field-name" :title="column.name">{{ column.name }}</span>
                      <span class="type-label" :class="column.type">{{ fieldLabels[column.type] }}</span>
                    </li>
                  </ul>
                </section>
                <MissingChart :columns="summary.columns" />
              </div>
            </div>
          </template>
        </main>
      </div>
      <UploadDialog v-if="capacity" v-model="uploadOpen" :capacity="capacity" @uploaded="onUploaded" />
    </div>
  </ElConfigProvider>
</template>
