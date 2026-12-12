import { afterEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiGet, buildUrl } from './client'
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

  it('4xx не повторяются, 5xx и сеть — до двух раз', () => {
    expect(shouldRetry(0, new ApiError(404, null))).toBe(false)
    expect(shouldRetry(0, new ApiError(451, null, true))).toBe(false)
    expect(shouldRetry(0, new ApiError(503, null))).toBe(true)
    expect(shouldRetry(2, new TypeError('Failed to fetch'))).toBe(false)
  })
})
