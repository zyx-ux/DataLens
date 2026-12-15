<script setup lang="ts">
import { init, use, type EChartsCoreOption, type EChartsType } from 'echarts/core'
import { BarChart, HeatmapChart, BoxplotChart, ScatterChart } from 'echarts/charts'
import { GridComponent, TooltipComponent, VisualMapComponent } from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'

use([BarChart, HeatmapChart, BoxplotChart, ScatterChart, GridComponent, TooltipComponent, VisualMapComponent, CanvasRenderer])
const props = defineProps<{ option: EChartsCoreOption; label: string }>()
const host = ref<HTMLDivElement>()
let chart: EChartsType | undefined
let observer: ResizeObserver | undefined
onMounted(() => {
  chart = init(host.value!)
  chart.setOption(props.option)
  observer = new ResizeObserver(() => chart?.resize())
  observer.observe(host.value!)
})
watch(() => props.option, option => chart?.setOption(option, true), { flush: 'post' })
onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
})
</script>

<template>
  <div ref="host" class="q-chart" role="img" :aria-label="label"></div>
</template>
