<script setup lang="ts">
import { computed } from 'vue'
import type { FieldQuality } from '../api'
import { fieldLabels, formatNumber } from '../format'
import { fieldFlag, isNumeric, percent } from './quality'

const props = defineProps<{ fields: FieldQuality[] }>()
const threshold = defineModel<number>({ required: true })
const valid = computed(() => Number.isFinite(threshold.value) && threshold.value >= 0)
const rows = computed(() => props.fields.map(f => ({
  ...f, flag: fieldFlag(f, valid.value ? threshold.value : 0),
})))
const low = computed(() => rows.value.filter(f => f.flag === '低方差').length)
</script>

<template>
  <section class="card q-section">
    <div class="q-heading">
      <h2>字段质量分析</h2>
      <label class="q-inline">低方差阈值
        <input v-model.number="threshold" type="number" min="0" step="any" aria-label="低方差阈值" />
      </label>
    </div>
    <p v-if="!valid" class="q-caption q-warning" role="alert">请输入非负阈值，当前暂停低方差检测。</p>
    <p class="q-caption">唯一值比例以有效值数为分母。样本方差和标准差按 n − 1 计算，低方差指 0 &lt; 方差 ≤ 阈值，请按字段单位调整。</p>
    <div class="q-totals">
      <div>常量字段 <strong>{{ fields.filter(f => f.constant).length }}</strong></div>
      <div>零方差字段 <strong>{{ fields.filter(f => f.zero_variance).length }}</strong></div>
      <div>低方差字段 <strong>{{ valid ? low : '—' }}</strong></div>
      <div>全缺失字段 <strong>{{ fields.filter(f => !f.count).length }}</strong></div>
    </div>
    <div class="table-scroll q-table" tabindex="0">
      <table class="data-table">
        <thead><tr>
          <th>字段名称</th><th>类型</th><th>有效值数</th><th>唯一值数</th><th>唯一值比例</th>
          <th>样本方差</th><th>样本标准差</th><th>检测结果</th><th>潜在异常值</th>
        </tr></thead>
        <tbody>
          <tr v-for="f in rows" :key="f.name">
            <th scope="row" :title="f.name">{{ f.name }}</th>
            <td><span class="type-label" :class="f.type">{{ fieldLabels[f.type] }}</span></td>
            <td>{{ formatNumber(f.count) }}</td><td>{{ formatNumber(f.unique) }}</td>
            <td>{{ percent(f.unique_rate) }}</td>
            <td :title="f.variance?.toString()">{{ formatNumber(f.variance) }}</td>
            <td :title="f.std?.toString()">{{ formatNumber(f.std) }}</td>
            <td>
              <span v-if="f.flag" class="q-tag">{{ f.flag }}</span>
              <span v-else-if="isNumeric(f) && f.variance === null">超出精度范围</span>
              <span v-else>—</span>
            </td>
            <td>{{ isNumeric(f) ? formatNumber(f.outlier_count) : '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p class="q-foot">零方差字段也计入常量。潜在异常值按概览的 1.5 倍 IQR 统计。非数值字段、样本不足或超出浮点表示范围时，相应统计显示为“—”。</p>
  </section>
</template>
