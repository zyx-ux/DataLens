<script setup lang="ts">
import { AlertCircle, LoaderCircle } from '@lucide/vue'
defineProps<{ error: string; loading: boolean }>()
defineEmits<{ retry: [] }>()
</script>

<template>
  <div v-if="error" class="card feedback-card" role="alert">
    <AlertCircle :size="19" /> {{ error }}
    <button class="secondary-button" @click="$emit('retry')">重新分析</button>
  </div>
  <div v-else-if="loading" class="card feedback-card" role="status">
    <LoaderCircle class="q-spin" :size="18" /> 正在分析全量数据，大文件可能需要更长时间…
  </div>
</template>
