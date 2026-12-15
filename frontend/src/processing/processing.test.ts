import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { api, type Step } from '../api'
import { actions, explanation, newStep, stepFields } from './steps'
import StepForm from './StepForm.vue'

afterEach(() => vi.unstubAllGlobals())

describe('processing workbench', () => {
  it('rebuilds downstream choices for editing and undo including fitted One-Hot fields', () => {
    const fields = ['x', 'category', 'y']
    const plan: Step[] = [
      { op: 'rename', field: 'x', name: 'value' },
      { op: 'encode', method: 'onehot', field: 'category', order: [] },
      { op: 'move', field: 'y', position: 1 },
      { op: 'drop', field: 'value' },
    ]
    const resolved: Step[] = [plan[0], { op: 'encode', method: 'onehot', field: 'category', order: ['A', 'B'] }]
    expect(stepFields(fields, plan, resolved)).toEqual(['y', 'category=A', 'category=B'])
    expect(stepFields(fields, plan.slice(0, -1), resolved)).toEqual(['y', 'value', 'category=A', 'category=B'])
    expect(fields[0]).toBe('x')
  })

  it.each(['linear', 'backward'] as const)('warns about future observations for %s', method => {
    expect(explanation({ op: 'missing', field: 'x', method, value: '' })).toContain('时间序列泄漏')
  })
  it.each(Object.keys(actions) as Step['op'][])('renders parameters and explanation for %s', async op => {
    const step = newStep(op, 'x')
    const html = await renderToString(h(StepForm, { fields: ['x', 'y'], modelValue: step }))
    expect(html).toContain(actions[op])
    expect(html).toContain(explanation(step))
    expect(html).toContain('y')
  })

  it('only includes a filename and preview fingerprint on explicit save', async () => {
    const fetchMock = vi.fn(async () => Response.json({}))
    vi.stubGlobal('fetch', fetchMock)
    const steps = [newStep('missing', 'x')]
    await api.process('abc', steps)
    await api.save('abc', steps, 'new.csv', 'checksum')
    expect(fetchMock).toHaveBeenNthCalledWith(1, '/api/datasets/abc/preview', expect.objectContaining({
      body: JSON.stringify({ steps }),
    }))
    expect(fetchMock).toHaveBeenNthCalledWith(2, '/api/datasets/abc/versions', expect.objectContaining({
      body: JSON.stringify({ steps, filename: 'new.csv', preview_hash: 'checksum' }),
    }))
  })
})
