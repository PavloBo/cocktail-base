import type { Language } from '../i18n/languages'

const API_BASE = '/api/v1'

export class ApiError extends Error {
  readonly status: number
  readonly detail: unknown
  /** 451: контент алкогольный, нужен гейт 18+. */
  readonly ageGate: boolean

  constructor(status: number, detail: unknown, ageGate = false) {
    super(typeof detail === 'string' ? detail : `HTTP ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.detail = detail
    this.ageGate = ageGate
  }
}

export type QueryParams = Record<
  string,
  string | number | boolean | readonly (string | number)[] | null | undefined
>

export function buildUrl(path: string, params: QueryParams = {}): string {
  const search = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) {
    if (value === undefined || value === null) continue
    if (Array.isArray(value)) for (const item of value) search.append(key, String(item))
    else search.append(key, String(value))
  }
  const query = search.toString()
  return `${API_BASE}${path}${query ? `?${query}` : ''}`
}

interface GetOptions {
  params?: QueryParams
  language: Language
  signal?: AbortSignal
}

async function request<T>(
  path: string,
  { params, language, signal }: GetOptions,
  init: RequestInit = {},
): Promise<T> {
  const response = await fetch(buildUrl(path, { ...params, lang: language }), {
    ...init,
    headers: { Accept: 'application/json', ...init.headers },
    signal,
  })
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
    const ageGate = Boolean(body && typeof body === 'object' && 'age_gate' in body && body.age_gate)
    throw new ApiError(response.status, detail, ageGate)
  }
  return (await response.json()) as T
}

export function apiGet<T>(path: string, options: GetOptions): Promise<T> {
  return request<T>(path, options)
}

/** POST с JSON-телом. Пока только для чтения данных (подбор), без побочных эффектов. */
export function apiPost<T>(path: string, body: unknown, options: GetOptions): Promise<T> {
  return request<T>(path, options, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  })
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
