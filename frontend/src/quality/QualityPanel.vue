<script setup lang="ts">
import {
  BookOpenText, ChartNoAxesCombined, Clock3, Columns3, Copy, FileSpreadsheet,
  Grid2X2, LayoutDashboard,
} from '@lucide/vue'
import { computed, defineAsyncComponent, reactive, ref, watch } from 'vue'
import { api, type DatasetSummary } from '../api'
import { isNumeric, outlierDefaults, useAnalysis } from './quality'
import type { MethodOptions, QualityTab } from './methods'
import AnalysisStatus from './AnalysisStatus.vue'
import QualityOverview from './QualityOverview.vue'
import MissingAnalysis from './MissingAnalysis.vue'
import DuplicateAnalysis from './DuplicateAnalysis.vue'
import OutlierAnalysis from './OutlierAnalysis.vue'
import FieldAnalysis from './FieldAnalysis.vue'
import TimeAnalysis from './TimeAnalysis.vue'
import './quality.css'

const MethodDialog = defineAsyncComponent(() => import('./MethodDialog.vue'))
const props = defineProps<{ dataset: DatasetSummary }>()
const tab = ref<QualityTab>('overview')
const showMethod = ref(false)
const tabs = [
  { id: 'overview', label: '质量概览', icon: LayoutDashboard },
  { id: 'missing', label: '缺失值', icon: Grid2X2 },
  { id: 'duplicates', label: '重复值', icon: Copy },
  { id: 'outliers', label: '异常值', icon: ChartNoAxesCombined },
  { id: 'fields', label: '字段质量', icon: Columns3 },
  { id: 'time', label: '时间序列', icon: Clock3 },
] as const

const { result: report, loading, error, reload } = useAnalysis(() => props.dataset.id, api.quality)
const options = reactive<MethodOptions>({
  filename: props.dataset.filename, fields: [], field: '', ...outlierDefaults('iqr'),
  varianceThreshold: 0.01, timeField: '', groupField: null, intervalSeconds: 86400,
  numericFields: [], booleanFields: [],
})
watch(report, (data) => {
  if (!data) return
  options.numericFields = data.fields.filter(isNumeric).map(f => f.name)
  options.booleanFields = data.fields.filter(f => f.type === 'boolean').map(f => f.name)
  options.field = data.fields.find(f => f.outlier_count > 0)?.name ?? options.numericFields[0] ?? ''
  options.timeField = data.fields.find(f => f.type === 'datetime')?.name ?? ''
})
const names = computed(() => report.value?.fields.map(f => f.name) ?? [])
</script>

<template>
  <section class="quality" aria-label="数据质量分析">
    <header class="q-intro">
      <h1>数据质量</h1>
      <div class="q-filename">
        <FileSpreadsheet :size="16" aria-hidden="true" />
        <span :title="dataset.filename">{{ dataset.filename }}</span>
        <span v-if="dataset.id === 'sample'" class="sample-badge">示例数据</span>
      </div>
      <button class="secondary-button" :disabled="!report" @click="showMethod = true">
        <BookOpenText :size="16" /> 方法与 Python
      </button>
    </header>
    <nav class="panel-nav q-tabs" aria-label="数据质量分析类型">
      <button v-for="item in tabs" :key="item.id" type="button"
        :aria-pressed="tab === item.id" @click="tab = item.id">
        <component :is="item.icon" :size="16" aria-hidden="true" /> {{ item.label }}
      </button>
    </nav>
    <AnalysisStatus :loading="loading" :error="error" @retry="reload" />
    <template v-if="report">
      <QualityOverview v-if="tab === 'overview'" :report="report" @open="tab = $event" />
      <MissingAnalysis v-else-if="tab === 'missing'" :report="report" />
      <DuplicateAnalysis v-else-if="tab === 'duplicates'" v-model="options.fields" :id="dataset.id" :names="names" />
      <OutlierAnalysis v-else-if="tab === 'outliers'" v-model:field="options.field"
        :method="options.method" @update:method="Object.assign(options, outlierDefaults($event))"
        v-model:threshold="options.threshold" :id="dataset.id" :names="options.numericFields" />
      <FieldAnalysis v-else-if="tab === 'fields'" v-model="options.varianceThreshold" :fields="report.fields" />
      <TimeAnalysis v-else v-model:field="options.timeField" v-model:group="options.groupField"
        v-model:interval="options.intervalSeconds" :id="dataset.id" :names="names" />
      <MethodDialog v-if="showMethod" v-model="showMethod" :tab="tab" :options="options" />
    </template>
  </section>
</template>
