<script setup lang="ts">
import { computed } from 'vue'
import type { Step } from '../api'
import { actions, explanation, newStep } from './steps'

const props = defineProps<{ fields: string[] }>()
const step = defineModel<Step>({ required: true })
const order = computed({
  get: () => step.value.op === 'encode' ? step.value.order.join('\n') : '',
  set: (text: string) => {
    if (step.value.op === 'encode') step.value.order = text ? text.split('\n') : []
  },
})
function changeAction(event: Event) {
  const op = (event.target as HTMLSelectElement).value as Step['op']
  step.value = newStep(op, 'field' in step.value ? step.value.field : props.fields[0])
}
</script>

<template>
  <label>操作
    <select :value="step.op" @change="changeAction">
      <option v-for="(label, key) in actions" :key="key" :value="key">{{ label }}</option>
    </select>
  </label>
  <label v-if="step.op !== 'deduplicate'">字段
    <select v-model="step.field">
      <option v-for="name in fields" :key="name">{{ name }}</option>
    </select>
  </label>
  <label v-if="step.op === 'missing'">处理方法
    <select v-model="step.method">
      <option value="median">中位数填充</option><option value="mean">均值填充</option>
      <option value="mode">众数填充</option><option value="constant">常数填充</option>
      <option value="delete">删除缺失行</option>
      <option value="forward">前向填充</option><option value="backward">后向填充</option>
      <option value="linear">线性插值</option>
    </select>
  </label>
  <label v-if="step.op === 'scale'">缩放方法<select v-model="step.method">
    <option value="zscore">Z-Score 标准化</option><option value="minmax">Min-Max 归一化</option>
  </select></label>
  <template v-if="step.op === 'encode'">
    <label>编码方法<select v-model="step.method">
      <option value="onehot">One-Hot 编码</option><option value="ordinal">Ordinal 编码</option>
    </select></label>
    <label>类别顺序（可选）<textarea v-model="order" rows="3" placeholder="每行一个类别，留空自动排序"></textarea></label>
  </template>
  <template v-if="step.op === 'deduplicate'">
    <p>勾选组合字段，留空按整行去重</p>
    <div class="checks">
      <label v-for="name in fields" :key="name"><input v-model="step.fields" type="checkbox" :value="name">{{ name }}</label>
    </div>
  </template>
  <template v-if="step.op === 'outliers'">
    <label>检测方法
      <select v-model="step.method" @change="step.threshold = step.method === 'iqr' ? 1.5 : 3">
        <option value="iqr">IQR</option><option value="zscore">Z-Score</option>
      </select>
    </label>
    <label>阈值 k<input v-model.number="step.threshold" type="number" min="0" max="1000000" step="any"></label>
    <label>处理方式<select v-model="step.action">
      <option value="mark">标记</option><option value="clip">截断</option><option value="delete">删除行</option>
    </select></label>
  </template>
  <label v-if="step.op === 'rename'">新名称<input v-model="step.name" maxlength="128"></label>
  <label v-if="step.op === 'move'">目标位置<input v-model.number="step.position" type="number" min="1" :max="fields.length"></label>
  <label v-if="step.op === 'convert'">目标类型<select v-model="step.target">
    <option value="text">文本</option><option value="integer">整数</option><option value="number">小数</option>
    <option value="datetime">日期时间</option><option value="boolean">布尔</option>
  </select></label>
  <template v-if="step.op === 'filter'">
    <label>条件类型<select v-model="step.kind" @change="step.comparison = 'eq'">
      <option value="number">数值</option><option value="category">类别</option><option value="time">时间</option>
    </select></label>
    <label>比较方式<select v-model="step.comparison">
      <option value="eq">等于</option><option value="ne">不等于</option>
      <template v-if="step.kind !== 'category'">
        <option value="gt">大于</option><option value="ge">大于等于</option>
        <option value="lt">小于</option><option value="le">小于等于</option>
      </template>
    </select></label>
  </template>
  <label v-if="step.op === 'filter' || (step.op === 'missing' && step.method === 'constant')">
    {{ step.op === 'filter' ? '比较值' : '填充值' }}<input v-model="step.value" maxlength="4096">
  </label>
  <p class="principle">{{ explanation(step) }}</p>
</template>
