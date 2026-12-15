<script setup lang="ts">
import { computed } from 'vue'
import { AlertCircle, ArrowUpRight, Columns3, Copy, Equal, Grid2X2, Percent, Rows3, ScanLine } from '@lucide/vue'
import type { QualityReport } from '../api'
import { formatNumber } from '../format'
import type { QualityTab } from './methods'
import { isNumeric, percent, selectFields } from './quality'
import MissingCharts from './MissingCharts.vue'

const props = defineProps<{ report: QualityReport }>()
defineEmits<{ open: [tab: QualityTab] }>()
const metrics = computed(() => {
  const q = props.report
  const numeric = q.fields.filter(isNumeric).length
  return [
    { name: '总行数', value: q.row_count, icon: Rows3, tone: 'mint', hint: '不含表头和空白记录' },
    { name: '总字段数', value: q.column_count, icon: Columns3, tone: 'blue', hint: numeric + ' 个数值字段' },
    { name: '缺失单元格', value: q.missing_cells, icon: Grid2X2, tone: 'amber', hint: '去除首尾空白后为空', tab: 'missing' },
    { name: '缺失单元格比例', value: percent(q.missing_rate), icon: Percent, tone: 'amber', hint: '占全部 ' + formatNumber(q.row_count * q.column_count) + ' 个单元格', tab: 'missing' },
    { name: '含缺失值的行', value: q.missing_rows, icon: ScanLine, tone: 'blue', hint: '占总行数 ' + percent(q.missing_rows / q.row_count), tab: 'missing' },
    { name: '完全重复行', value: q.duplicate_rows, icon: Copy, tone: 'violet', hint: '含首条，冗余 ' + formatNumber(q.redundant_rows) + ' 行', tab: 'duplicates' },
    { name: '潜在异常值', value: q.outlier_count, icon: AlertCircle, tone: 'amber', hint: numeric ? '1.5 × IQR，按单元格计' : '无可检测的数值字段', tab: 'outliers' },
    { name: '常量字段', value: q.constant_fields, icon: Equal, tone: 'mint', hint: '仅一种非缺失值', tab: 'fields' },
  ] as const
})
const top = computed(() => selectFields(props.report.fields, '', 'all', 'missing', true).slice(0, 8))
</script>

<template>
  <div class="metrics q-metrics">
    <component :is="'tab' in metric ? 'button' : 'section'" v-for="metric in metrics"
      :key="metric.name" class="card metric" @click="'tab' in metric && $emit('open', metric.tab)">
      <span class="metric-icon" :class="metric.tone"><component :is="metric.icon" :size="19" aria-hidden="true" /></span>
      <div class="metric-body">
        <h3>{{ metric.name }}</h3>
        <div class="metric-value">{{ typeof metric.value === 'number' ? formatNumber(metric.value) : metric.value }}</div>
        <p>{{ metric.hint }}</p>
      </div>
      <ArrowUpRight v-if="'tab' in metric" class="q-jump" :size="14" aria-hidden="true" />
    </component>
  </div>
  <MissingCharts :fields="top" :bins="report.heatmap" :overview="true" :total="report.fields.length" @details="$emit('open', 'missing')" />
</template>
