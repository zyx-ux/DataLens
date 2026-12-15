<script setup lang="ts">
import { computed } from 'vue'
import { ChevronRight } from '@lucide/vue'
import type { FieldQuality, HeatBin } from '../api'
import { formatNumber } from '../format'
import { heatCells, percent } from './quality'
import AnalysisChart from './AnalysisChart.vue'

const props = defineProps<{
  fields: (FieldQuality & { index: number })[]
  bins: HeatBin[]
  total: number
  overview?: boolean
}>()
defineEmits<{ details: [] }>()
const height = computed(() => Math.max(192, props.fields.length * 32 + 44) + 'px')
const bucket = computed(() => props.bins[0].end)
const yAxis = computed(() => ({
  type: 'category', inverse: true, data: props.fields.map(f => f.name),
  axisLabel: { interval: 0, color: '#405a50', fontSize: 11, width: 98, overflow: 'truncate' },
  axisTick: { show: false }, axisLine: { show: false },
}))
const tooltip = { renderMode: 'richText', confine: true }
const bars = computed(() => ({
  animation: false,
  grid: { top: 12, bottom: 32, left: 110, right: 60 },
  tooltip: {
    ...tooltip, trigger: 'axis', axisPointer: { type: 'shadow' },
    formatter: ([p]: { dataIndex: number }[]) => {
      const f = props.fields[p.dataIndex]
      return f.name + '\n缺失 ' + formatNumber(f.missing) + ' 个 · ' + percent(f.missing_rate)
    },
  },
  xAxis: {
    type: 'value', min: 0, max: props.fields.some(f => f.missing) ? undefined : 100, splitNumber: 4,
    splitLine: { lineStyle: { color: '#e2ebe6', type: 'dashed' } },
    axisLabel: { color: '#60706a', fontSize: 11, formatter: '{value}%', hideOverlap: true },
  },
  yAxis: yAxis.value,
  series: [{
    type: 'bar', data: props.fields.map(f => f.missing_rate * 100),
    barMaxWidth: 14, showBackground: true, backgroundStyle: { color: '#f3f7f5', borderRadius: 3 },
    itemStyle: { color: '#389973', borderRadius: [0, 3, 3, 0] },
    label: { show: true, position: 'right', color: '#284c3f', fontSize: 11,
      formatter: (p: { dataIndex: number }) => percent(props.fields[p.dataIndex].missing_rate) },
  }],
}))
const heatmap = computed(() => ({
  animation: false,
  grid: { top: 12, bottom: 32, left: 110, right: 24 },
  tooltip: {
    ...tooltip,
    formatter: (p: { data: number[] }) => {
      const [x, y, rate] = p.data
      const bin = props.bins[x], f = props.fields[y]
      const range = bin.start === bin.end ? bin.start : bin.start + '–' + bin.end
      return f.name + ' · 第 ' + range + ' 行\n缺失 ' + bin.missing[f.index] + ' 个 · ' + percent(rate)
    },
  },
  xAxis: {
    type: 'category', data: props.bins.map(b => String(b.start)), axisTick: { show: false },
    axisLine: { show: false }, axisLabel: { color: '#60706a', fontSize: 11, hideOverlap: true },
  },
  yAxis: yAxis.value,
  visualMap: {
    type: 'continuous', show: false, dimension: 2, min: 0, max: 1,
    inRange: { color: ['#eaf3ee', '#95d8b7', '#55b48e', '#26805e', '#0c513d'] },
  },
  series: [{
    type: 'heatmap', data: heatCells(props.bins, props.fields),
    itemStyle: { borderWidth: 1, borderColor: '#fff' },
    emphasis: { itemStyle: { borderWidth: 1, borderColor: '#127154' } },
  }],
}))
</script>

<template>
  <div v-if="fields.length" class="q-charts">
    <section class="card q-section">
      <header class="q-heading">
        <h2>各字段缺失率</h2>
        <button v-if="overview" class="q-link" @click="$emit('details')">缺失值分析 <ChevronRight :size="14" /></button>
      </header>
      <p class="q-caption">缺失数 ÷ 总行数 · {{ overview && total > fields.length ? '两图均展示缺失最多的 8 个字段' : '共 ' + fields.length + ' 个字段' }}</p>
      <div class="q-chart-scroll" tabindex="0">
        <AnalysisChart :option="bars" :style="{ height }" :label="fields.map(f => f.name + ' ' + percent(f.missing_rate)).join('，')" />
      </div>
    </section>
    <section class="card q-section">
      <header class="q-heading">
        <h2>缺失值分布热力图</h2>
        <span class="q-legend">0% <span></span> 100%</span>
      </header>
      <p class="q-caption">{{ bucket === 1 ? '横轴为数据行号，每格对应一个单元格' : '按原顺序每 ' + formatNumber(bucket) + ' 行聚合，横轴为起始行号，颜色表示段内缺失率' }}</p>
      <div class="q-chart-scroll" tabindex="0">
        <AnalysisChart :option="heatmap" :style="{ height }" :label="'各字段在 ' + bins.length + ' 个连续行区间内的缺失率，颜色越深缺失越多'" />
      </div>
    </section>
  </div>
</template>
