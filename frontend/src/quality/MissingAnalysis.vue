<script setup lang="ts">
import { computed, ref } from 'vue'
import { ArrowDown, ArrowUp, ArrowUpDown, Search } from '@lucide/vue'
import type { QualityReport } from '../api'
import { fieldLabels, formatNumber } from '../format'
import { percent, selectFields, type MissingFilter, type SortKey } from './quality'
import MissingCharts from './MissingCharts.vue'

const props = defineProps<{ report: QualityReport }>()
const search = ref('')
const filter = ref<MissingFilter>('all')
const sort = ref<SortKey>('missing')
const desc = ref(true)
const fields = computed(() => selectFields(props.report.fields, search.value, filter.value, sort.value, desc.value))
const columns = [
  ['name', '字段名称'], ['count', '有效值数'], ['missing', '缺失数'], ['missing_rate', '缺失率'],
] as const
function changeSort(key: SortKey) {
  desc.value = sort.value === key ? !desc.value : key !== 'name'
  sort.value = key
}
</script>

<template>
  <section class="card q-section">
    <div class="q-heading">
      <h2>缺失值统计</h2>
      <div class="q-controls">
        <label class="q-search"><Search :size="15" />
          <input v-model="search" type="search" placeholder="搜索字段" aria-label="搜索字段" />
        </label>
        <select v-model="filter" aria-label="按缺失情况筛选">
          <option value="all">全部字段</option>
          <option value="missing">含缺失值</option>
          <option value="complete">无缺失值</option>
          <option value="empty">全缺失</option>
        </select>
      </div>
    </div>
    <p class="q-caption">去除首尾空白后为空即缺失，NA 和 0 均为有效值。点击表头排序，图表随筛选和排序更新。</p>
    <div class="table-scroll q-table" tabindex="0">
      <table class="data-table">
        <thead><tr>
          <th v-for="[key, label] in columns" :key="key" scope="col"
            :aria-sort="sort !== key ? 'none' : desc ? 'descending' : 'ascending'">
            <button class="q-sort" @click="changeSort(key)">{{ label }}
              <component :is="key !== sort ? ArrowUpDown : desc ? ArrowDown : ArrowUp" :size="13" />
            </button>
          </th>
          <th scope="col">字段类型</th>
        </tr></thead>
        <tbody>
          <tr v-for="f in fields" :key="f.name">
            <th scope="row" :title="f.name">{{ f.name }}</th>
            <td>{{ formatNumber(f.count) }}</td>
            <td>{{ formatNumber(f.missing) }}</td>
            <td><div class="q-rate">{{ percent(f.missing_rate) }}
              <span><i :style="{ width: f.missing_rate * 100 + '%' }"></i></span>
            </div></td>
            <td><span class="type-label" :class="f.type">{{ fieldLabels[f.type] }}</span></td>
          </tr>
          <tr v-if="!fields.length"><td class="empty-table" colspan="5">没有符合条件的字段。</td></tr>
        </tbody>
      </table>
    </div>
  </section>
  <MissingCharts :fields="fields" :bins="report.heatmap" :total="report.column_count" />
</template>
