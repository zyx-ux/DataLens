<script setup lang="ts">
import { ElDialog } from 'element-plus'
import { CloudUpload, FileSpreadsheet, X } from '@lucide/vue'
import { nextTick, ref, watch } from 'vue'
import { api, type Capacity, type DatasetSummary } from '../api'
import { formatBytes, formatNumber } from '../format'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ capacity: Capacity }>()
const emit = defineEmits<{ uploaded: [dataset: DatasetSummary] }>()
const input = ref<HTMLInputElement>()
const selection = ref<File>()
const dragging = ref(false)
const uploading = ref(false)
const percent = ref(0)
const error = ref('')

function reset() {
  selection.value = undefined
  error.value = ''
  dragging.value = false
  if (input.value) input.value.value = ''
}

function choose(file: File | undefined) {
  reset()
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.csv')) error.value = '请选择扩展名为 .csv 的文件。'
  else if (file.size > props.capacity.max_upload_bytes) {
    error.value = `文件大小超过 ${formatBytes(props.capacity.max_upload_bytes)} 上限。`
  }
  else if (file.size === 0) error.value = '所选文件为空。'
  else selection.value = file
}

function drop(event: DragEvent) {
  dragging.value = false
  if (uploading.value) return
  const files = event.dataTransfer?.files
  if (files && files.length > 1) {
    reset()
    error.value = '每次请选择一个 CSV 文件。'
    return
  }
  choose(files?.[0])
}

async function upload() {
  const file = selection.value
  if (!file || uploading.value) return
  uploading.value = true
  percent.value = 0
  error.value = ''
  try {
    const dataset = await api.upload(file, (value) => { percent.value = value })
    open.value = false
    emit('uploaded', dataset)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : '上传失败，请重试。'
  } finally {
    uploading.value = false
  }
}

watch(open, async (visible) => {
  if (!visible) {
    await nextTick()
    reset()
  }
})
</script>

<template>
  <ElDialog
    v-model="open"
    title="上传数据集"
    width="min(490px, calc(100vw - 32px))"
    :close-on-click-modal="!uploading"
    :close-on-press-escape="!uploading"
    :show-close="!uploading"
    destroy-on-close
  >
    <p class="upload-hint">
      请选择带表头的 UTF-8 CSV 文件。上限 {{ formatBytes(capacity.max_upload_bytes) }}、
      {{ formatNumber(capacity.max_rows) }} 行、{{ formatNumber(capacity.max_columns) }} 列和
      {{ formatNumber(capacity.max_cells) }} 个数据单元格，以先达到的限制为准。
    </p>
    <input
      ref="input"
      class="sr-only"
      type="file"
      accept=".csv,text/csv"
      tabindex="-1"
      aria-label="选择 CSV 文件"
      @change="choose(($event.target as HTMLInputElement).files?.[0])"
    />
    <button
      type="button"
      class="dropzone"
      :class="{ dragging }"
      :disabled="uploading"
      @click="input?.click()"
      @dragover.prevent="dragging = true"
      @dragleave="dragging = false"
      @drop.prevent="drop"
    >
      <span class="dropzone-icon"><CloudUpload :size="25" aria-hidden="true" /></span>
      <strong>{{ selection ? '重新选择文件' : '点击选择或拖入 CSV' }}</strong>
      <span>支持 .csv 文件</span>
    </button>
    <div v-if="selection" class="selected-file">
      <FileSpreadsheet :size="17" aria-hidden="true" />
      <strong :title="selection.name">{{ selection.name }}</strong>
      <span>{{ formatBytes(selection.size) }}</span>
      <button type="button" class="icon-button" aria-label="移除所选文件" :disabled="uploading" @click="reset">
        <X :size="17" aria-hidden="true" />
      </button>
    </div>
    <p v-if="error" class="error-message" role="alert">{{ error }}</p>
    <div v-if="uploading" role="status">
      <template v-if="percent < 100">
        <progress :value="percent" max="100" aria-label="文件上传进度"></progress> {{ percent }}%
      </template>
      <p v-else>文件已发送。正在校验记录并计算全量统计，大文件可能需要更长时间。</p>
    </div>
    <template #footer>
      <button type="button" class="secondary-button" :disabled="uploading" @click="open = false">取消</button>
      <button type="button" class="primary-button" :disabled="!selection || uploading" @click="upload">
        {{ uploading ? '处理中…' : '上传文件' }}
      </button>
    </template>
  </ElDialog>
</template>
