import { describe, expect, it, vi } from 'vitest'
import { h, ref, shallowRef } from 'vue'
import { renderToString } from 'vue/server-renderer'
import OutlierAnalysis from './OutlierAnalysis.vue'

vi.mock('./quality', async (importOriginal) => {
  const original = await importOriginal<typeof import('./quality')>()
  return {
    ...original,
    useAnalysis: () => ({
      result: shallowRef({
        field: 'reading', method: 'zscore', threshold: 1, count: 3, outlier_count: 2,
        lower: 10000000000000000, upper: 10000000000000004,
        box: [10000000000000000, 10000000000000000, 10000000000000002, 10000000000000004, 10000000000000004],
        preview: [
          { row_number: 1, value: 10000000000000000, direction: 'lower' },
          { row_number: 3, value: 10000000000000004, direction: 'upper' },
        ],
      }),
      loading: ref(false), error: ref(''), reload: () => undefined,
    }),
  }
})

describe('outlier direction labels', () => {
  it('uses the computed direction when floating-point display bounds equal flagged values', async () => {
    const html = await renderToString(h(OutlierAnalysis, {
      id: 'sample', names: ['reading'], field: 'reading', method: 'zscore', threshold: 1,
    }))
    expect(html.match(/<span class="q-tag">低于下界<\/span>/g)).toHaveLength(1)
    expect(html.match(/<span class="q-tag">高于上界<\/span>/g)).toHaveLength(1)
  })
})
