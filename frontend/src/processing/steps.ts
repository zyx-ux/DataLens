import type { Step } from '../api'

export const actions = {
  missing: '缺失值处理', deduplicate: '重复值处理', outliers: '异常值处理',
  drop: '删除字段', rename: '重命名字段', move: '调整字段顺序', convert: '类型转换', filter: '条件筛选',
  scale: '数值缩放', encode: '类别编码',
}

export function newStep(op: Step['op'], field: string): Step {
  switch (op) {
    case 'missing': return { op, field, method: 'median', value: '' }
    case 'deduplicate': return { op, fields: [] }
    case 'outliers': return { op, field, method: 'iqr', action: 'mark', threshold: 1.5 }
    case 'drop': return { op, field }
    case 'rename': return { op, field, name: '' }
    case 'move': return { op, field, position: 1 }
    case 'convert': return { op, field, target: 'text' }
    case 'filter': return { op, field, kind: 'number', comparison: 'eq', value: '' }
    case 'scale': return { op, field, method: 'zscore' }
    case 'encode': return { op, field, method: 'onehot', order: [] }
  }
}

export function explanation(step: Step) {
  switch (step.op) {
    case 'missing':
      return {
        delete: '保留该列非空的记录。适用于缺失较少且随机的情形，可能改变样本分布。',
        constant: '空值替换为指定常数 c。适合有明确缺省含义的字段，注意与真实值区分。',
        mean: '用有效值均值 μ = Σxᵢ / n 填充。适合对称分布，极端值会影响结果，填充会降低变异性。',
        median: '按有效值排序取中位数 Q₂，偶数个取中间两项均值。适合偏态数据，可能压低方差。',
        mode: '取频数最大的有效文本 argmaxₓ count(x)，并列取先出现者。适合类别，可能放大多数类。',
        forward: '取上一有效观测 xⱼ，j < i。适合状态延续的序列，保留开头缺失。请先确认行序与分组。',
        backward: '取下一有效观测 xⱼ，j > i。适合回溯分析，保留末尾缺失。使用未来信息，存在时间序列泄漏风险。',
        linear: '按行号在有效端点 a、b 之间插值，xᵢ = xₐ + (xᵦ − xₐ)(i − a)/(b − a)。仅用于等距序列，首尾不外推。使用未来信息，存在时间序列泄漏风险。',
      }[step.method]
    case 'deduplicate': return '按去除首尾空白后的文本组合分组，空值相等。每组保留首行，移除 Σ(nᵢ − 1) 行。请核实重复测量。'
    case 'outliers': return (step.method === 'iqr'
      ? '偏态数据可用 IQR = Q₃ − Q₁，区间 [Q₁ − k·IQR, Q₃ + k·IQR]。分位数线性插值。'
      : '近似正态数据可用 μ ± kσ，σ = √(Σ(xᵢ − μ)² / n)。常量列无标记。') +
      '排除缺失，严格越界才处理。截断取最近边界，标记新增 _outlier 列。请先核实实验原因。'
    case 'drop': return '从结果移除所选列。适用于冗余字段，至少保留一列。'
    case 'rename': return '替换列名，保留原顺序与取值。新名称必须唯一。'
    case 'move': return '将所选列移至指定位置，其余字段保持相对顺序。首列位置为 1。'
    case 'convert': return '用于统一字段含义。文本保留原文，布尔接受 true、false、1、0。日期按 ISO 转 UTC。非法值会阻止执行。'
    case 'filter': return '保留满足条件的记录，排除该列缺失行。数值按十进制比较，类别区分大小写，ISO 时间无时区时按 UTC。'
    case 'scale': return (step.method === 'zscore'
      ? '标准化 z = (x − μ)/σ，σ = √(Σ(xᵢ − μ)²/n)。适合比较量纲不同的连续测量。'
      : '归一化 y = (x − min)/(max − min)。适合映射到 [0, 1]，极端值影响范围。') +
      '按有效值拟合，保留缺失，常量列无法缩放。'
    case 'encode': return (step.method === 'ordinal'
      ? '有序类别映射为顺序索引 0…K−1。请核对顺序的研究含义。'
      : '无序类别拆为 K 列，指示量 1[x = c]。原字段被替换，缺失行各列留空。') +
      '默认按 Unicode 排序，排除缺失。'
  }
}

export function stepFields(input: string[], steps: Step[], resolved: Step[] = []) {
  const fields = [...input]
  for (const [index, step] of steps.entries()) {
    if (!('field' in step)) continue
    const i = fields.indexOf(step.field)
    if (i < 0) continue
    if (step.op === 'drop') fields.splice(i, 1)
    if (step.op === 'rename' && step.name) fields[i] = step.name
    if (step.op === 'move') fields.splice(step.position - 1, 0, fields.splice(i, 1)[0])
    if (step.op === 'outliers' && step.action === 'mark') fields.push(step.field + '_outlier')
    if (step.op === 'encode' && step.method === 'onehot') {
      const previous = resolved[index]
      const fitted = previous?.op === 'encode' && previous.field === step.field ? previous.order : []
      const keys = step.order.length ? step.order : fitted
      if (keys.length) fields.splice(i, 1, ...keys.map(key => `${step.field}=${key}`))
    }
  }
  return fields
}
