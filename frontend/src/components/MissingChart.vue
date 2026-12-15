<script setup lang="ts">
import { BarChart } from 'echarts/charts'
import { GridComponent, TooltipComponent } from 'echarts/components'
import { init, use, type EChartsType } from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { computed, onBeforeUnmount, ref, watchPostEffect } from 'vue'
import type { ColumnStats } from '../api'

use([BarChart, GridComponent, TooltipComponent, CanvasRenderer])

const props = defineProps<{ columns: ColumnStats[] }>()
const host = ref<HTMLDivElement>()
const fields = computed(() => props.columns
  .filter((column) => column.missing > 0)
  .sort((a, b) => b.missing - a.missing)
  .slice(0, 5))
const accessibleLabel = computed(() => fields.value
  .map((column) => `${column.name} 缺失 ${column.missing} 个值`).join('，'))
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined

watchPostEffect(() => {
  const element = host.value
  const columns = fields.value
  if (!element) {
    observer?.disconnect()
    chart?.dispose()
    chart = undefined
    return
  }
  if (!chart) {
    chart = init(element)
    observer = new ResizeObserver(() => chart?.resize())
    observer.observe(element)
  }
  chart.setOption({
    animation: false,
    grid: { left: 104, right: 28, top: 3, bottom: 23 },
    tooltip: { trigger: 'axis', renderMode: 'richText', confine: true },
    xAxis: {
      type: 'value',
      minInterval: 1,
      splitNumber: 4,
      axisLabel: { color: '#60706a', fontSize: 11 },
      splitLine: { lineStyle: { color: '#edf1ef', type: 'dashed' } },
    },
    yAxis: {
      type: 'category',
      inverse: true,
      data: columns.map((column) => column.name),
      axisLabel: { color: '#53645e', fontSize: 11, width: 96, overflow: 'truncate' },
      axisTick: { show: false },
      axisLine: { show: false },
    },
    series: [{
      name: '缺失值',
      type: 'bar',
      data: columns.map((column) => column.missing),
      barMaxWidth: 13,
      itemStyle: { color: '#3f9e7b', borderRadius: [0, 3, 3, 0] },
      label: { show: true, position: 'right', color: '#38554a', fontSize: 11, width: 23, overflow: 'truncate' },
    }],
  }, true)
})

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <section class="card side-card chart-card" aria-labelledby="missing-title">
    <div class="side-card-heading">
      <h2 id="missing-title">缺失值分布</h2>
      <span v-if="fields.length" class="side-meta">前 {{ fields.length }} 列</span>
    </div>
    <div v-if="fields.length" ref="host" class="chart" role="img" :aria-label="accessibleLabel"></div>
    <p v-else class="chart-empty">此数据集没有缺失值。</p>
  </section>
</template>
