<script setup lang="ts">
import { ElDialog } from 'element-plus'
import { Copy } from '@lucide/vue'
import { computed, ref } from 'vue'
import { getMethod, type MethodOptions, type QualityTab } from './methods'

const open = defineModel<boolean>({ required: true })
const props = defineProps<{ tab: QualityTab; options: MethodOptions }>()
const method = computed(() => getMethod(props.tab, props.options))
const message = ref('')
async function copy() {
  try {
    await navigator.clipboard.writeText(method.value.code)
    message.value = '已复制'
  } catch {
    message.value = '无法访问剪贴板，请选中代码后复制。'
  }
}
</script>

<template>
  <ElDialog v-model="open" :title="method.title" width="min(780px, calc(100vw - 28px))" top="6vh" class="q-method" append-to-body>
    <dl>
      <dt>算法原理</dt><dd>{{ method.principle }}</dd>
      <dt>数学公式</dt><dd class="q-formula">{{ method.formula }}</dd>
      <dt>参数说明</dt><dd>{{ method.parameters }}</dd>
      <dt>适用场景</dt><dd>{{ method.usage }}</dd>
      <dt>注意事项</dt><dd>{{ method.caution }}</dd>
    </dl>
    <div class="q-heading"><h2>Python 示例</h2>
      <span role="status">{{ message }}</span>
      <button class="secondary-button" @click="copy"><Copy :size="14" /> 复制代码</button>
    </div>
    <p>在原始 CSV 所在目录运行，或将文件名替换为本地路径。示例使用 Python 3.12、Pandas 和 NumPy。</p>
    <pre tabindex="0"><code>{{ method.code }}</code></pre>
  </ElDialog>
</template>
