import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiGet, buildUrl, onSessionLost, onViewerChanged } from './client'
import { shouldRetry } from './queryClient'

afterEach(() => vi.unstubAllGlobals())

describe('API-клиент', () => {
  it('собирает query: массивы повторяются, пустые значения пропускаются', () => {
    expect(buildUrl('/cocktails', { tag: ['sour', 'iba'], q: null, page: 2, x: undefined })).toBe(
      '/api/v1/cocktails?tag=sour&tag=iba&page=2',
    )
  })

  it('451 превращается в ApiError с флагом age_gate', async () => {
    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: 'Age confirmation required', age_gate: true }), {
          status: 451,
        }),
      ),
    )
    const error = await apiGet('/cocktails/mojito', { language: 'en' }).catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect(error).toMatchObject({ status: 451, ageGate: true, detail: 'Age confirmation required' })
  })

  it('ответ не JSON — ошибка без детали', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue(new Response('<html>', { status: 502 })))
    await expect(apiGet('/x', { language: 'ru' })).rejects.toMatchObject({
      status: 502,
      ageGate: false,
    })
  })

  it('ответ для вошедшего: 401 — обновить сессию и повторить с тем же X-Viewer', async () => {
    document.cookie = 'csrf_token=csrf; path=/'
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(JSON.stringify({ detail: 'session_expired' }), { status: 401 }),
      )
      .mockResolvedValueOnce(new Response(null, { status: 204 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ slug: 'fizz--u7' }), { status: 200 }))
    vi.stubGlobal('fetch', fetchMock)
    const card = await apiGet('/cocktails/fizz--u7', { language: 'ru', viewer: 7 })
    expect(card).toEqual({ slug: 'fizz--u7' })
    const sent = fetchMock.mock.calls.map(([url, init]) => ({
      url: String(url),
      headers: (init as RequestInit).headers as Record<string, string>,
    }))
    expect(sent[0].url).toBe('/api/v1/cocktails/fizz--u7?lang=ru')
    expect(sent[0].headers['X-Viewer']).toBe('7')
    expect(sent[1].url).toBe('/api/v1/auth/refresh')
    expect(sent[2].headers['X-Viewer']).toBe('7')
  })

  it('refresh: сеть не ответила — не выходим; отказал — выходим; другой пользователь — спросить', async () => {
    document.cookie = 'csrf_token=csrf; path=/'
    const lost = vi.fn()
    const changed = vi.fn()
    const offLost = onSessionLost(lost)
    const offChanged = onViewerChanged(changed)
    const expired = () =>
      new Response(JSON.stringify({ detail: 'session_expired' }), { status: 401 })
    const card = () => apiGet('/cocktails/fizz--u7', { language: 'ru', viewer: 7 })

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValueOnce(expired()).mockRejectedValueOnce(new TypeError('offline')),
    )
    await expect(card()).rejects.toMatchObject({ status: 401 })
    expect(lost).not.toHaveBeenCalled()

    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(expired())
        .mockResolvedValueOnce(new Response('{}', { status: 401 })),
    )
    await expect(card()).rejects.toMatchObject({ status: 401 })
    expect(lost).toHaveBeenCalledTimes(1)

    vi.stubGlobal(
      'fetch',
      vi
        .fn()
        .mockResolvedValueOnce(expired())
        .mockResolvedValueOnce(new Response(null, { status: 204 }))
        .mockResolvedValueOnce(expired()),
    )
    await expect(card()).rejects.toMatchObject({ status: 401 })
    expect(changed).toHaveBeenCalledTimes(1)
    expect(lost).toHaveBeenCalledTimes(1)
    offLost()
    offChanged()
  })

  it('гостю 401 на каталоге не обновляет сессию', async () => {
    const fetchMock = vi.fn().mockResolvedValue(new Response('{}', { status: 401 }))
    vi.stubGlobal('fetch', fetchMock)
    await expect(apiGet('/cocktails/x', { language: 'ru' })).rejects.toMatchObject({ status: 401 })
    expect(fetchMock).toHaveBeenCalledTimes(1)
  })

  it('4xx не повторяются, 5xx и сеть — до двух раз', () => {
    expect(shouldRetry(0, new ApiError(404, null))).toBe(false)
    expect(shouldRetry(0, new ApiError(451, null, true))).toBe(false)
    expect(shouldRetry(0, new ApiError(503, null))).toBe(true)
    expect(shouldRetry(2, new TypeError('Failed to fetch'))).toBe(false)
  })
})
