import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { api, type Step } from '../api'
import { actions, explanation, newStep } from './steps'
import StepForm from './StepForm.vue'

afterEach(() => vi.unstubAllGlobals())

describe('processing workbench', () => {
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
