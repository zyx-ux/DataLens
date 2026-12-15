<script setup lang="ts">
import { ElOption, ElSelect } from 'element-plus'
import 'element-plus/es/components/select/style/css'
import { api } from '../api'
import { formatNumber } from '../format'
import { percent, useAnalysis } from './quality'
import AnalysisStatus from './AnalysisStatus.vue'

const props = defineProps<{ id: string; names: string[] }>()
const fields = defineModel<string[]>({ required: true })
const { result, loading, error, reload } = useAnalysis(
  () => [...fields.value], (keys, signal) => api.duplicates(props.id, keys, signal), 180,
)
</script>

<template>
  <section class="card q-section">
    <header class="q-heading">
      <h2>{{ fields.length ? '字段组合重复检测' : '完全重复行检测' }}</h2>
      <button v-if="fields.length" class="q-link" @click="fields = []">恢复全字段</button>
    </header>
    <div class="q-form">
      <label class="q-wide">比较字段
        <ElSelect v-model="fields" multiple filterable clearable placeholder="全部字段，可选择一个或多个字段" aria-label="比较字段">
          <ElOption v-for="name in names" :key="name" :label="name" :value="name" />
        </ElSelect>
      </label>
    </div>
    <p class="q-foot">按去除首尾空白后的文本组合比较，空值视为相同。重复记录含每组首条，冗余记录为每组保留首条后的其余记录。比例均以总行数为分母。</p>
  </section>
  <AnalysisStatus :loading="loading" :error="error" @retry="reload" />
  <section v-if="result" class="card q-section">
    <div class="q-totals">
      <div>重复记录 <strong>{{ formatNumber(result.duplicate_rows) }}</strong> {{ percent(result.duplicate_rate) }}</div>
      <div>冗余记录 <strong>{{ formatNumber(result.redundant_rows) }}</strong> {{ percent(result.redundant_rate) }}</div>
      <div>重复组数 <strong>{{ formatNumber(result.group_count) }}</strong></div>
    </div>
    <template v-if="result.preview.length">
      <header class="q-heading">
        <h2>重复记录预览</h2>
        <span>按原始顺序显示前 {{ result.preview.length }} 条</span>
      </header>
      <p class="q-caption">行号从首条数据起算，组首行相同表示属于同一组。仅展示检测结果，原始记录保持不变。</p>
      <div class="table-scroll q-table" tabindex="0">
        <table class="data-table">
          <thead><tr>
            <th>行号</th><th>组首行</th><th>组内行数</th><th>标记</th>
            <th v-for="name in names" :key="name" :title="name" :class="{ 'q-key': result.fields.includes(name) }">{{ name }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in result.preview" :key="r.row_number">
              <th scope="row">{{ formatNumber(r.row_number) }}</th>
              <td>{{ formatNumber(r.first_row) }}</td>
              <td>{{ formatNumber(r.group_size) }}</td>
              <td><span :class="{ 'q-tag': r.first_row !== r.row_number }">{{ r.first_row === r.row_number ? '首条' : '冗余' }}</span></td>
              <td v-for="(v, i) in r.values" :key="i" :title="v">{{ v.trim() ? v : '—' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </template>
    <p v-else class="q-empty" role="status">当前字段组合没有重复记录。</p>
  </section>
</template>
