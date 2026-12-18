<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Download, History, Play, Plus, Save, Undo2 } from '@lucide/vue'
import { api, type Capacity, type DatasetPage, type DatasetSummary, type ProcessingPreview, type Recipe, type Step, type VersionRecord } from '../api'
import { formatBytes, formatNumber } from '../format'
import StepForm from './StepForm.vue'
import SampleTable from './SampleTable.vue'
import { actions, newStep, stepFields } from './steps'
import './processing.css'

const props = defineProps<{ dataset: DatasetSummary; page?: DatasetPage; capacity?: Capacity }>()
const emit = defineEmits<{ saved: [dataset: DatasetSummary]; select: [id: string] }>()
const dataset = props.dataset
const overBudget = computed(() => props.capacity &&
  (dataset.size_bytes > props.capacity.max_work_bytes ||
   dataset.row_count * dataset.column_count > props.capacity.max_work_cells))
const fields = dataset.columns.map(column => column.name)
const preferred = dataset.columns.find(c => c.numeric && c.missing) ?? dataset.columns.find(c => c.numeric)
const steps = ref<Step[]>([newStep('missing', preferred?.name ?? fields[0])])
const active = ref(0)
const recipes = ref<Recipe[]>([])
const recipeName = ref('')
const recipeIndex = ref(-1)
const message = ref('')
const resolved = ref<Step[]>([])
const inputFields = computed(() => stepFields(fields, steps.value.slice(0, active.value), resolved.value))
const future = computed(() => steps.value.some(step => step.op === 'missing' &&
  (step.method === 'linear' || step.method === 'backward')))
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

watch(steps, () => {
  preview.value = undefined
  message.value = ''
  error.value = ''
}, { deep: true, flush: 'sync' })

function append() {
  const names = preview.value?.after.columns ?? stepFields(fields, steps.value, resolved.value)
  steps.value.push(newStep('missing', names[0] ?? ''))
  active.value = steps.value.length - 1
}

function undo() {
  active.value = Math.max(0, steps.value.length - 2)
  steps.value.pop()
}

function loadRecipe() {
  const recipe = recipes.value[recipeIndex.value]
  if (!recipe) return
  active.value = 0
  resolved.value = []
  steps.value = JSON.parse(JSON.stringify(recipe.steps))
}

async function saveRecipe() {
  busy.value = '正在保存配置…'
  error.value = ''
  try {
    const saved = await api.saveRecipe({ name: recipeName.value.trim(), steps: steps.value })
    recipes.value.unshift(saved)
    recipeIndex.value = 0
    message.value = `已保存配置「${saved.name}」`
    recipeName.value = ''
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '保存配置失败。'
  } finally {
    busy.value = ''
  }
}

function downloadScript() {
  if (!preview.value) return
  const url = URL.createObjectURL(new Blob([preview.value.script], { type: 'text/x-python;charset=utf-8' }))
  const link = document.createElement('a')
  link.href = url
  link.download = 'process.py'
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

async function execute(save = false) {
  if (busy.value || overBudget.value) return
  busy.value = save ? '正在保存派生版本…' : '正在处理全部记录…'
  error.value = ''
  try {
    if (save && preview.value) {
      const result = await api.save(dataset.id, steps.value, filename.value.trim(), preview.value.preview_hash)
      emit('saved', result)
    } else {
      const result = await api.process(dataset.id, steps.value)
      resolved.value = result.changes.map(change => change.step)
      preview.value = result
    }
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '处理失败，请重试。'
  } finally {
    busy.value = ''
  }
}

onMounted(async () => {
  try {
    const [records, configs] = await Promise.all([api.history(dataset.id), api.recipes()])
    history.value = records
    recipes.value = configs
  } catch {
    error.value = '读取版本历史或配置失败，请重新打开预处理面板。'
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
      <fieldset class="card editor" :disabled="!!busy || overBudget">
        <h2>处理流水线</h2>
        <div class="step-list">
          <button v-for="(step, i) in steps" :key="i" :aria-pressed="i === active" @click="active = i">
            {{ i + 1 }} · {{ actions[step.op] }} <span>{{ 'field' in step ? step.field : step.fields.join('、') || '整行' }}</span>
          </button>
        </div>
        <div class="proc-row">
          <button class="secondary-button" :disabled="steps.length >= 32" @click="append"><Plus :size="14" />添加步骤</button>
          <button class="secondary-button" :disabled="steps.length < 2" @click="undo"><Undo2 :size="14" />撤销末步</button>
        </div>
        <StepForm :key="active" v-model="steps[active]" :fields="inputFields" />
        <p v-if="future" class="risk">时间序列泄漏风险 · 后向填充或插值使用未来信息。请确认行序，按单条序列处理。</p>
        <button class="primary-button" @click="execute()"><Play :size="15" />{{ preview ? '重新执行预览' : '运行预览' }}</button>
        <p class="risk">数据泄漏风险 · 统计量按当前全表有效值拟合。预测研究应先划分数据，仅用训练集拟合。</p>
        <details class="recipes" :open="!!recipes.length">
          <summary>处理配置</summary>
          <label v-if="recipes.length">复用已有配置
            <select v-model="recipeIndex"><option :value="-1">选择配置</option>
              <option v-for="(recipe, i) in recipes" :key="recipe.name" :value="i">{{ recipe.name }}</option>
            </select>
          </label>
          <button v-if="recipes.length" class="secondary-button" :disabled="recipeIndex < 0" @click="loadRecipe">替换当前步骤</button>
          <label>配置名称<input v-model="recipeName" maxlength="80" placeholder="预览通过后可保存"></label>
          <button class="secondary-button" :disabled="!preview || !recipeName.trim()" @click="saveRecipe">保存配置</button>
          <p v-if="message" role="status">{{ message }}</p>
        </details>
      </fieldset>
      <div class="proc-results">
        <p v-if="overBudget && capacity" class="card feedback-card" role="status">
          当前数据集超过预处理预算（{{ formatBytes(capacity.max_work_bytes) }} 或
          {{ formatNumber(capacity.max_work_cells) }} 个单元格）。仍可查看历史、分析质量和导出当前 CSV。
        </p>
        <p v-if="busy" class="card feedback-card" role="status">{{ busy }}</p>
        <p v-if="error" class="card feedback-card error-message" role="alert">{{ error }}</p>
        <section v-if="!preview" class="card proc-empty">
          <h2>处理前 · {{ dataset.filename }}</h2>
          <p>当前 {{ formatNumber(dataset.row_count) }} 行、{{ dataset.column_count }} 列，缺失 {{ formatNumber(dataset.missing_cells) }} 个单元格。</p>
          <SampleTable v-if="page" :columns="fields" :rows="page.rows.slice(0, 10)" />
          <p v-if="page?.truncated_cells">当前页中的长单元格只显示前 512 个字符，完整内容可通过 CSV 导出查看。</p>
          <p>显示预览第 {{ page?.page ?? 1 }} 页的前 10 行。运行预览后可核对全表变化，再保存为独立数据集。</p>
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
              <SampleTable v-bind="preview[side]" />
            </template>
            <p v-for="(change, i) in preview.changes" :key="i">
              第 {{ i + 1 }} 步 · {{ actions[change.step.op] }} · 涉及 {{ formatNumber(change.affected) }} 行
              <span v-if="change.step.op === 'encode'"> · 类别顺序 {{ change.step.order.join('、') }}</span>
            </p>
          </section>
          <div class="card proc-row save-version">
            <label>派生文件名<input v-model="filename" maxlength="255" :disabled="!!busy"></label>
            <button class="primary-button" :disabled="!!busy || !filename.trim().endsWith('.csv')" @click="execute(true)">
              <Save :size="16" />保存为派生数据集
            </button>
          </div>
          <details class="card proc-code">
            <summary>Python 处理脚本</summary>
            <div class="proc-row">
              <button class="secondary-button" @click="downloadScript"><Download :size="16" />下载 process.py</button>
              <p>使用当前父版本 CSV，指定新的输出路径。脚本校验输入与结果。</p>
            </div>
            <pre tabindex="0">{{ preview.script }}</pre>
          </details>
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
