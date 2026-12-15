<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Download, History, Play, Save } from '@lucide/vue'
import { api, type DatasetSummary, type ProcessingPreview, type VersionRecord } from '../api'
import { formatNumber } from '../format'
import StepForm from './StepForm.vue'
import { actions, newStep } from './steps'
import './processing.css'

const props = defineProps<{ dataset: DatasetSummary }>()
const emit = defineEmits<{ saved: [dataset: DatasetSummary]; select: [id: string] }>()
const dataset = props.dataset
const fields = dataset.columns.map(column => column.name)
const preferred = dataset.columns.find(c => c.numeric && c.missing) ?? dataset.columns.find(c => c.numeric)
const step = ref(newStep('missing', preferred?.name ?? fields[0]))
const preview = ref<ProcessingPreview>()
const history = ref<VersionRecord[]>([])
const filename = ref(dataset.filename.slice(0, -4).slice(0, 230) + '_处理.csv')
const busy = ref('')
const error = ref('')
const stats = computed(() => {
  const changes = preview.value?.changes
  if (!changes) return []
  const labels = { rows: '数据行数', columns: '字段数量', missing: '缺失单元格' }
  return (Object.keys(labels) as Array<keyof typeof labels>).map(key => ({
    label: labels[key], before: changes[0].before[key], after: changes[changes.length - 1].after[key],
  }))
})

watch(step, () => { preview.value = undefined }, { deep: true })

async function execute(save = false) {
  if (busy.value) return
  busy.value = save ? '正在保存派生版本…' : '正在处理全部记录…'
  error.value = ''
  try {
    if (save && preview.value) {
      const result = await api.save(dataset.id, [step.value], filename.value.trim(), preview.value.preview_hash)
      emit('saved', result)
    } else {
      preview.value = await api.process(dataset.id, [step.value])
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '处理失败，请重试。'
  } finally {
    busy.value = ''
  }
}

onMounted(async () => {
  try {
    history.value = await api.history(dataset.id)
  } catch {
    error.value = '读取版本历史失败，请重新打开预处理面板。'
  }
})
</script>

<template>
  <section class="processing">
    <header class="proc-row">
      <h1>数据预处理</h1>
      <span>{{ dataset.filename }} · {{ dataset.parent_id ? '派生版本' : '只读原件' }}</span>
      <a class="secondary-button" :href="`/api/datasets/${dataset.id}/csv`" :download="dataset.filename">
        <Download :size="16" />导出当前 CSV
      </a>
    </header>
    <div class="proc-layout">
      <fieldset class="card editor" :disabled="!!busy">
        <h2>操作与参数</h2>
        <StepForm v-model="step" :fields="fields" />
        <button class="primary-button" @click="execute()"><Play :size="15" />运行预览</button>
        <p class="risk">数据泄漏风险 · 统计量按当前全表有效值拟合。预测研究应先划分数据，仅用训练集拟合。</p>
      </fieldset>
      <div class="proc-results">
        <p v-if="busy" class="card feedback-card" role="status">{{ busy }}</p>
        <p v-if="error" class="card feedback-card error-message" role="alert">{{ error }}</p>
        <section v-if="!preview" class="card proc-empty">
          <h2>处理前后对照</h2>
          <p>当前 {{ formatNumber(dataset.row_count) }} 行、{{ dataset.column_count }} 列，缺失 {{ formatNumber(dataset.missing_cells) }} 个单元格。</p>
          <p>运行预览后可核对全表变化，再保存为独立数据集。</p>
        </section>
        <template v-else>
          <div class="proc-stats">
            <div v-for="stat in stats" :key="stat.label" class="card">
              <p>{{ stat.label }}</p>
              <strong>{{ formatNumber(stat.before) }} → {{ formatNumber(stat.after) }}</strong>
            </div>
          </div>
          <section class="card comparisons">
            <p>预览各取前 10 行，统计覆盖全部记录。数值运算使用双精度。</p>
            <template v-for="side in (['before', 'after'] as const)" :key="side">
              <h2>{{ side === 'before' ? '处理前' : '处理后 · 尚未保存' }}</h2>
              <div class="table-scroll" tabindex="0">
                <table class="data-table">
                  <thead><tr><th v-for="name in preview[side].columns" :key="name" :title="name">{{ name }}</th></tr></thead>
                  <tbody><tr v-for="(row, i) in preview[side].rows" :key="i">
                    <td v-for="(cell, j) in row" :key="j" :title="cell">
                      <span v-if="cell.trim()">{{ cell }}</span><span v-else class="missing" aria-label="缺失">—</span>
                    </td>
                  </tr></tbody>
                </table>
              </div>
            </template>
            <p v-for="(change, i) in preview.changes" :key="i">
              第 {{ i + 1 }} 步 · {{ actions[change.step.op] }} · 涉及 {{ formatNumber(change.affected) }} 行
            </p>
          </section>
          <div class="card proc-row save-version">
            <label>派生文件名<input v-model="filename" maxlength="255" :disabled="!!busy"></label>
            <button class="primary-button" :disabled="!!busy || !filename.trim().endsWith('.csv')" @click="execute(true)">
              <Save :size="16" />保存为派生数据集
            </button>
          </div>
        </template>
      </div>
    </div>
    <section class="card versions">
      <h2><History :size="17" />处理历史 · 同源版本</h2>
      <p v-if="!history.length">当前来源尚无派生版本。</p>
      <details v-for="item in history" :key="item.id" :open="item.id === dataset.id">
        <summary>{{ item.parent_filename }} → {{ item.filename }} · {{ new Date(item.created_at).toLocaleString() }}
          {{ item.id === dataset.id ? ' · 当前版本' : '' }}</summary>
        <div v-for="(change, index) in item.changes" :key="index">
          <strong>{{ index + 1 }}. {{ actions[change.step.op] }} · 涉及 {{ change.affected }} 行</strong>
          <p>行 {{ change.before.rows }} → {{ change.after.rows }} · 列 {{ change.before.columns }} → {{ change.after.columns }}
            · 缺失 {{ change.before.missing }} → {{ change.after.missing }}</p>
          <code>{{ JSON.stringify(change.step) }}</code>
        </div>
        <p>输入 SHA-256 · {{ item.input_sha256 }}</p><p>输出 SHA-256 · {{ item.output_sha256 }}</p>
        <div class="proc-row">
          <button class="secondary-button" @click="emit('select', item.source_id)">原始数据</button>
          <button class="secondary-button" @click="emit('select', item.parent_id)">父版本</button>
          <button v-if="item.id !== dataset.id" class="secondary-button" @click="emit('select', item.id)">打开此版本</button>
        </div>
      </details>
    </section>
  </section>
</template>
