<script setup lang="ts">
import { computed } from 'vue'
import { api, type OutlierRequest } from '../api'
import { formatNumber } from '../format'
import { percent, useAnalysis } from './quality'
import AnalysisStatus from './AnalysisStatus.vue'
import AnalysisChart from './AnalysisChart.vue'

const props = defineProps<{ id: string; names: string[] }>()
const field = defineModel<string>('field', { required: true })
const method = defineModel<OutlierRequest['method']>('method', { required: true })
const threshold = defineModel<number>('threshold', { required: true })
const valid = computed(() => threshold.value > 0 && threshold.value <= 1e6)
const { result, loading, error, reload } = useAnalysis(
  () => field.value && valid.value ? { field: field.value, method: method.value, threshold: threshold.value } : null,
  (params, signal) => api.outliers(props.id, params, signal), 200,
)
const labels = ['最小值', 'Q1', '中位数', 'Q3', '最大值']
const option = computed(() => {
  const r = result.value
  if (!r) return {}
  const magnitude = Math.max(...r.box.map(Math.abs))
  const scale = magnitude > 1e12 || (magnitude > 0 && magnitude < 1e-6) ? magnitude : 1
  return {
    animation: false,
    grid: { left: 46, right: 46, top: 8, bottom: 32 },
    tooltip: {
      renderMode: 'richText', confine: true,
      formatter: (p: { seriesIndex: number; dataIndex: number }) => {
        if (!p.seriesIndex) return r.box.map((v, i) => labels[i] + '  ' + formatNumber(v)).join('\n')
        const point = r.preview[p.dataIndex]
        return '第 ' + point.row_number + ' 行 · ' + formatNumber(point.value)
      },
    },
    yAxis: { type: 'category', data: [r.field], show: false },
    xAxis: {
      type: 'value', scale: true, splitNumber: 5,
      axisLabel: { color: '#60706a', hideOverlap: true, formatter: (v: number) => formatNumber(v * scale) },
      splitLine: { lineStyle: { type: 'dashed', color: '#e2ebe6' } },
    },
    series: [
      { type: 'boxplot', boxWidth: [20, 48], data: [r.box.map(v => v / scale)],
        itemStyle: { color: '#cef0df', borderColor: '#157354', borderWidth: 2 } },
      { type: 'scatter', data: r.preview.map(p => [p.value / scale, 0]), symbolSize: 9,
        itemStyle: { color: '#dc8429', borderColor: '#fff', borderWidth: 1 } },
    ],
  }
})
</script>

<template>
  <section class="card q-section">
    <header class="q-heading"><h2>潜在异常值检测</h2></header>
    <p v-if="!names.length" class="q-empty">没有可检测的数值字段。请检查数据是否全为空，或包含文本、单位及前导零。</p>
    <template v-else>
      <div class="q-form">
        <label>数值字段
          <select v-model="field"><option v-for="name in names" :key="name" :value="name">{{ name }}</option></select>
        </label>
        <label>检测方法
          <select v-model="method">
            <option value="iqr">IQR 四分位距法</option>
            <option value="zscore">Z-Score 标准分数法</option>
          </select>
        </label>
        <label>{{ method === 'iqr' ? 'IQR 倍数' : '绝对 Z 值阈值' }}
          <input v-model.number="threshold" type="number" min="0" max="1000000" step="any" />
        </label>
      </div>
      <p v-if="!valid" class="q-foot q-warning" role="alert">检测参数须大于 0 且不超过 1,000,000。</p>
      <p v-else class="q-foot">{{ method === 'iqr' ? '仅标记低于 Q1 − k × IQR 或高于 Q3 + k × IQR 的数值。' : '使用总体标准差，仅标记绝对 Z 值超过阈值的观测。' }}缺失值不参与计算，标记不会修改或删除数据。</p>
    </template>
  </section>
  <AnalysisStatus :loading="loading" :error="error" @retry="reload" />
  <template v-if="result">
    <section class="card q-section">
      <div class="q-totals">
        <div>有效值 <strong>{{ formatNumber(result.count) }}</strong></div>
        <div>潜在异常值 <strong>{{ formatNumber(result.outlier_count) }}</strong> {{ percent(result.outlier_count / result.count) }}</div>
        <div>下界 <strong :title="result.lower?.toString()">{{ formatNumber(result.lower) }}</strong></div>
        <div>上界 <strong :title="result.upper?.toString()">{{ formatNumber(result.upper) }}</strong></div>
      </div>
      <header class="q-heading">
        <h2>箱线图</h2><span v-if="result.preview.length" class="q-dot">潜在异常值 · 前 {{ result.preview.length }} 条</span>
      </header>
      <p v-if="result.count < 2" class="q-caption q-warning">只有一个有效值，无法可靠判断异常。</p>
      <p v-else-if="result.box[0] === result.box[4]" class="q-caption">所有有效值相同，箱体与两端重合，无潜在异常值。</p>
      <p v-else class="q-caption">两端为观测最小值与最大值。箱体覆盖中间 50% 的观测，中线表示中位数。</p>
      <p v-if="result.lower === null || result.upper === null" class="q-caption">超出浮点表示范围的界限显示为“—”。</p>
      <AnalysisChart :option="option" style="height: 148px" :label="field + ' 的箱线图，五数概括见下方'" />
      <div class="q-five"><span v-for="(v, i) in result.box" :key="i">{{ labels[i] }} <b :title="String(v)">{{ formatNumber(v) }}</b></span></div>
    </section>
    <section v-if="result.preview.length" class="card q-section">
      <header class="q-heading"><h2>潜在异常记录</h2><span>按原始顺序最多显示 100 条</span></header>
      <div class="table-scroll q-table" tabindex="0">
        <table class="data-table">
          <thead><tr><th>数据行号</th><th :title="field">{{ field }}</th><th>位置</th></tr></thead>
          <tbody><tr v-for="item in result.preview" :key="item.row_number">
            <th scope="row">{{ formatNumber(item.row_number) }}</th>
            <td :title="String(item.value)">{{ formatNumber(item.value) }}</td>
            <td><span class="q-tag">{{ item.direction === 'lower' ? '低于下界' : '高于上界' }}</span></td>
          </tr></tbody>
        </table>
      </div>
    </section>
  </template>
</template>
