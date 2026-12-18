import { afterEach, describe, expect, it, vi } from 'vitest'
import { api } from './api'

afterEach(() => vi.unstubAllGlobals())

describe('dataset API', () => {
  it('uploads original file bytes with an encoded filename', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ id: 'new' }, { status: 201 }))
    vi.stubGlobal('fetch', fetchMock)
    const file = new File(['a,b\r\n1,2\r\n'], '实验 & 结果.csv', { type: 'text/csv' })
    await expect(api.upload(file)).resolves.toMatchObject({ id: 'new' })
    expect(fetchMock).toHaveBeenCalledWith(
      '/api/datasets?filename=%E5%AE%9E%E9%AA%8C+%26+%E7%BB%93%E6%9E%9C.csv',
      { method: 'POST', headers: { 'Content-Type': 'text/csv' }, body: file },
    )
  })

  it('passes page and page size to the preview endpoint', async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({ rows: [['001']] }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(api.rows('example', 2, 20)).resolves.toMatchObject({ rows: [['001']] })
    expect(fetchMock).toHaveBeenCalledWith('/api/datasets/example/rows?page=2&page_size=20', undefined)
  })

  it('displays the server upload error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      Response.json({ code: 'file_too_large', message: '文件超过大小上限。' }, { status: 413 }),
    ))
    await expect(api.upload(new File(['a\n1'], 'large.csv'))).rejects.toThrow('文件超过大小上限。')
  })

  it('reports upload transfer progress and forwards the server analysis response', async () => {
    const file = new File(['a\n1'], 'sample.csv')
    const progress = vi.fn()
    class UploadRequest {
      upload: { onprogress?: (event: { lengthComputable: boolean; loaded: number; total: number }) => void;
                onload?: () => void } = {}
      onload?: () => void
      status = 201
      response = { id: 'new' }
      open = vi.fn()
      setRequestHeader = vi.fn()
      send(body: File) {
        expect(body).toBe(file)
        expect(this.open).toHaveBeenCalledWith('POST', '/api/datasets?filename=sample.csv')
        this.upload.onprogress?.({ lengthComputable: true, loaded: 1, total: 3 })
        this.upload.onload?.()
        this.onload?.()
      }
    }
    vi.stubGlobal('XMLHttpRequest', UploadRequest)
    await expect(api.upload(file, progress)).resolves.toEqual({ id: 'new' })
    expect(progress.mock.calls).toEqual([[33], [100]])
  })

  it('reports an unreachable backend', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    await expect(api.list()).rejects.toThrow('无法连接到 DataLens 后端')
  })

  it('sends only the selected quality settings to the encoded dataset path', async () => {
    const fetchMock = vi.fn(async () => Response.json({}))
    vi.stubGlobal('fetch', fetchMock)
    const signal = new AbortController().signal
    const id = 'lab/1'
    const path = '/api/datasets/lab%2F1/quality'
    const fields = ['站点', 'a,b']
    const outliers = { field: 'v', method: 'zscore', threshold: 2.25 } as const
    const time = { field: 't', group_field: '站点', interval_seconds: 900, page: 2, page_size: 20 }
    await api.quality(id, signal)
    await api.duplicates(id, fields, signal)
    await api.outliers(id, outliers, signal)
    await api.time(id, time, signal)
    expect(fetchMock).toHaveBeenNthCalledWith(1, path, { signal })
    for (const [suffix, params] of [['duplicates', { fields }], ['outliers', outliers], ['time', time]]) {
      expect(fetchMock).toHaveBeenCalledWith(path + '/' + suffix, {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(params), signal,
      })
    }
  })

  it('surfaces quality validation messages', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(
      Response.json({ code: 'invalid_field', message: '所选字段不存在。' }, { status: 422 }),
    ))
    await expect(api.duplicates('sample', ['x'])).rejects.toThrow('所选字段不存在。')
  })
})
