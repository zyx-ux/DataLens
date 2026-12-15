<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { ElPagination } from 'element-plus'
import { api, type TimeGroup } from '../api'
import { formatNumber } from '../format'
import { useAnalysis } from './quality'
import AnalysisStatus from './AnalysisStatus.vue'

const props = defineProps<{ id: string; names: string[] }>()
const field = defineModel<string>('field', { required: true })
const group = defineModel<string | null>('group', { required: true })
const interval = defineModel<number>('interval', { required: true })
const units = [
  { name: '周', seconds: 604800 }, { name: '天', seconds: 86400 }, { name: '小时', seconds: 3600 },
  { name: '分钟', seconds: 60 }, { name: '秒', seconds: 1 },
]
const unit = ref(units.find(u => interval.value > 0 && interval.value % u.seconds === 0)?.seconds ?? 86400)
const amount = ref(interval.value / unit.value)
const seconds = computed(() => amount.value * unit.value)
const valid = computed(() => Number.isInteger(seconds.value) && seconds.value > 0 && seconds.value <= 31536000)
const page = ref(1)
watch(seconds, value => interval.value = value)
watch([field, group, seconds], () => {
  if (field.value === group.value) group.value = null
  page.value = 1
})
const { result, loading, error, reload } = useAnalysis(
  () => field.value && valid.value && field.value !== group.value ? {
    field: field.value, group_field: group.value, interval_seconds: seconds.value, page: page.value, page_size: 20,
  } : null,
  (params, signal) => api.time(props.id, params, signal), 200,
)
const totals = computed(() => result.value?.totals)
const gapGroups = computed(() => result.value?.groups.filter(g => g.gap_count) ?? [])
function groupLabel(g: TimeGroup) {
  return g.group === null ? '全部数据' : g.group || '（空值）'
}
function stamp(s: string | null) {
  return s?.replace('T', ' ').replace(/Z$/, '') ?? '—'
}
function status(g: TimeGroup) {
  if (!g.analyzable_groups) return '时间点不足'
  if (g.missing_points) return '存在缺口'
  return g.off_grid_count ? '偏离网格' : '连续'
}
</script>

<template>
  <section class="card q-section">
    <header class="q-heading"><h2>时间序列质量分析</h2></header>
    <div class="q-form">
      <label>时间字段
        <select v-model="field">
          <option disabled value="">选择时间字段</option>
          <option v-for="name in names" :key="name" :value="name">{{ name }}</option>
        </select>
      </label>
      <label>分组字段
        <select v-model="group">
          <option :value="null">不分组</option>
          <option v-for="name in names.filter(n => n !== field)" :key="name" :value="name">{{ name }}</option>
        </select>
      </label>
      <div>预期采样间隔
        <div class="q-controls">
          <input v-model.number="amount" type="number" min="0" step="any" aria-label="预期采样间隔" />
          <select v-model="unit" aria-label="采样间隔单位">
            <option v-for="u in units" :key="u.name" :value="u.seconds">{{ u.name }}</option>
          </select>
        </div>
      </div>
    </div>
    <p v-if="!valid" class="q-foot q-warning" role="alert">间隔须能换算为 1 至 31,536,000 之间的整数秒。</p>
    <p v-else class="q-foot">按 UTC 解析 ISO 日期和时间，无时区时视为 UTC。从各组最早有效时间起，按固定间隔检测到最晚时间，偏离网格的观测不填补缺口。</p>
  </section>
  <p v-if="!field" class="card q-empty">未识别出完整的时间字段。若有部分可解析的日期，请选择相应列。每组至少需要两个不同时间点，例如 2026-01-01 和 2026-01-02。</p>
  <AnalysisStatus :loading="loading" :error="error" @retry="reload" />
  <template v-if="result && totals">
    <section class="card q-section">
      <div class="q-totals">
        <div>重复时间记录 <strong>{{ formatNumber(totals.duplicate_rows) }}</strong></div>
        <div>缺失时间点 <strong>{{ totals.analyzable_groups ? formatNumber(totals.missing_points) : '—' }}</strong></div>
        <div>缺失区间 <strong>{{ totals.analyzable_groups ? formatNumber(totals.gap_count) : '—' }}</strong></div>
        <div>最大连续缺失 <strong>{{ totals.analyzable_groups ? formatNumber(totals.max_gap) : '—' }}</strong> 点</div>
      </div>
      <header class="q-heading"><h2>分组统计</h2><span>共 {{ formatNumber(result.group_count) }} 组 · {{ formatNumber(totals.analyzable_groups) }} 组可判断连续性</span></header>
      <p class="q-caption">有效 {{ formatNumber(totals.valid_count) }} 行，空值 {{ formatNumber(totals.missing_count) }} 行，解析失败 {{ formatNumber(totals.invalid_count) }} 行。重复时间记录含组内首条，冗余 {{ formatNumber(totals.redundant_rows) }} 行。偏离网格的不同时间点共 {{ formatNumber(totals.off_grid_count) }} 个。</p>
      <p v-if="!totals.analyzable_groups" role="status" class="q-caption q-warning">
        {{ !totals.valid_count ? '时间字段没有可解析的 ISO 日期或日期时间，请检查格式或选择其他字段。' : '每组的不同有效时间点均不足两个，无法判断连续性。请检查分组或时间字段。' }}
      </p>
      <div class="table-scroll q-table" tabindex="0">
        <table class="data-table">
          <thead><tr>
            <th>分组</th><th>连续性</th><th>缺失点</th><th>区间数</th><th>最大连续缺失</th><th>偏离网格</th>
            <th>重复行</th><th>冗余行</th><th>有效行</th><th>不同时间点</th><th>空值</th><th>解析失败</th>
            <th>最早时间 (UTC)</th><th>最晚时间 (UTC)</th>
          </tr></thead>
          <tbody><tr v-for="(g, index) in result.groups" :key="index">
            <th scope="row" :title="groupLabel(g)">{{ groupLabel(g) }}</th>
            <td><span :class="{ 'q-tag': status(g) !== '连续' }">{{ status(g) }}</span></td>
            <td v-for="key in (['missing_points', 'gap_count', 'max_gap', 'off_grid_count'] as const)" :key="key">
              {{ g.analyzable_groups ? formatNumber(g[key]) : '—' }}
            </td>
            <td v-for="key in (['duplicate_rows', 'redundant_rows', 'valid_count', 'unique_count', 'missing_count', 'invalid_count'] as const)" :key="key">
              {{ formatNumber(g[key]) }}
            </td>
            <td :title="stamp(g.start)">{{ stamp(g.start) }}</td><td :title="stamp(g.end)">{{ stamp(g.end) }}</td>
          </tr></tbody>
        </table>
      </div>
      <div v-if="result.group_count > result.page_size" class="table-footer table-controls">
        <ElPagination v-model:current-page="page" :page-size="result.page_size" :total="result.group_count"
          layout="prev,pager,next" background size="small" :pager-count="5" />
      </div>
    </section>
    <section v-if="gapGroups.length" class="card q-section">
      <header class="q-heading"><h2>连续缺失区间</h2><span>本页每组最多显示前 20 段，含起止时间点</span></header>
      <div class="table-scroll q-table" tabindex="0">
        <table class="data-table">
          <thead><tr><th>分组</th><th>缺失开始 (UTC)</th><th>缺失结束 (UTC)</th><th>连续缺失点数</th></tr></thead>
          <tbody v-for="(g, i) in gapGroups" :key="i">
            <tr v-for="gap in g.gaps" :key="gap.start">
              <th scope="row" :title="groupLabel(g)">{{ groupLabel(g) }}</th>
              <td :title="stamp(gap.start)">{{ stamp(gap.start) }}</td><td :title="stamp(gap.end)">{{ stamp(gap.end) }}</td>
              <td>{{ formatNumber(gap.length) }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </template>
</template>
