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
  /** Кем клиент себя считает (id вошедшего) — для ответов со своими записями. */
  viewer?: number | null
  /** Режим HTTP-кеша браузера (`no-cache` — сверить с сервером, не брать сохранённое). */
  cache?: RequestCache
}

// --- CSRF и сессия ---------------------------------------------------------------

const CSRF_COOKIE = 'csrf_token'
const UNSAFE = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])

function readCsrfCookie(): string | null {
  for (const part of document.cookie.split(';')) {
    const [key, ...rest] = part.trim().split('=')
    if (key === CSRF_COOKIE) return rest.join('=') || null
  }
  return null
}

let csrfRequest: Promise<string> | null = null

/** Токен CSRF из cookie; если её нет — сервер выдаёт новую (GET /auth/csrf). */
async function csrfToken(): Promise<string> {
  const existing = readCsrfCookie()
  if (existing) return existing
  csrfRequest ??= fetch(buildUrl('/auth/csrf'), { headers: { Accept: 'application/json' } })
    .then(async (response) => {
      if (!response.ok) throw new ApiError(response.status, null)
      const body = (await response.json()) as { csrf_token: string }
      return readCsrfCookie() ?? body.csrf_token
    })
    .finally(() => {
      csrfRequest = null
    })
  return csrfRequest
}

/** Чем кончилось обновление сессии: обновлена, сервер отказал, не дозвонились. */
type RefreshOutcome = 'ok' | 'denied' | 'failed'

async function sendRefresh(): Promise<RefreshOutcome> {
  const response = await fetch(buildUrl('/auth/refresh'), {
    method: 'POST',
    headers: { 'X-CSRF-Token': await csrfToken() },
  })
  // 409 — тот же токен только что обновила другая вкладка: новые cookie уже у браузера.
  if (response.ok || response.status === 409) return 'ok'
  // 5xx — сервер не ответил по существу: сессия, может быть, жива.
  return response.status >= 500 ? 'failed' : 'denied'
}

let refreshRequest: Promise<RefreshOutcome> | null = null

function refreshOutcome(): Promise<RefreshOutcome> {
  const locks = typeof navigator === 'undefined' ? undefined : navigator.locks
  refreshRequest ??= (locks ? locks.request('drink-refresh', sendRefresh) : sendRefresh())
    .catch((): RefreshOutcome => 'failed')
    .finally(() => {
      refreshRequest = null
    })
  return refreshRequest
}

/**
 * Обновить сессию по refresh-cookie. Внутри вкладки — один запрос на всех, кто
 * получил 401 одновременно; между вкладками — по очереди (Web Locks): вкладка,
 * дождавшаяся своей очереди, отправит уже новый токен, а не тот, что только что
 * сменился (сервер счёл бы старый токен украденным).
 */
export async function refreshSession(): Promise<boolean> {
  return (await refreshOutcome()) === 'ok'
}

type SessionLostListener = () => void
const sessionLostListeners = new Set<SessionLostListener>()

/** Сессия кончилась (401 на личных данных, сервер отказал в обновлении) — интерфейс выходит. */
export function onSessionLost(listener: SessionLostListener): () => void {
  sessionLostListeners.add(listener)
  return () => sessionLostListeners.delete(listener)
}

const viewerChangedListeners = new Set<SessionLostListener>()

/**
 * Сессия жива, но сервер видит другого пользователя (в соседней вкладке вошли
 * под другим аккаунтом): интерфейсу пора спросить, кто вошёл.
 */
export function onViewerChanged(listener: SessionLostListener): () => void {
  viewerChangedListeners.add(listener)
  return () => viewerChangedListeners.delete(listener)
}

async function request<T>(
  path: string,
  { params, language, signal, viewer, cache }: GetOptions,
  init: RequestInit = {},
  retried = false,
): Promise<T> {
  const method = init.method ?? 'GET'
  const headers: Record<string, string> = {
    Accept: 'application/json',
    ...(init.headers as Record<string, string> | undefined),
  }
  if (viewer != null) headers['X-Viewer'] = String(viewer)
  // Подбор только читает (POST — из-за размера тела): сервер не требует CSRF.
  if (UNSAFE.has(method) && path !== '/match') headers['X-CSRF-Token'] = await csrfToken()
  const response = await fetch(buildUrl(path, { ...params, lang: language }), {
    ...init,
    headers,
    signal,
    cache,
  })
  // Access-токен живёт 15 минут: на личных данных (и на ответах для вошедшего,
  // `X-Viewer`) при 401 пробуем обновить сессию.
  if (response.status === 401 && (path.startsWith('/me') || viewer != null)) {
    const outcome = retried ? null : await refreshOutcome()
    if (outcome === 'ok') {
      return request<T>(path, { params, language, signal, viewer, cache }, init, true)
    }
    if (outcome === 'denied') {
      for (const listener of sessionLostListeners) listener()
    } else if (retried && viewer != null) {
      // Обновили — а сервер всё равно видит не того: вошёл другой пользователь.
      for (const listener of viewerChangedListeners) listener()
    } else if (retried) {
      for (const listener of sessionLostListeners) listener()
    }
    // 'failed' — сеть или сервер не ответили: сессия, может быть, жива, не выходим.
  }
  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null)
    const detail = body && typeof body === 'object' && 'detail' in body ? body.detail : null
    const ageGate = Boolean(body && typeof body === 'object' && 'age_gate' in body && body.age_gate)
    throw new ApiError(response.status, detail, ageGate)
  }
  if (response.status === 204 || response.status === 202) {
    return (await response.json().catch(() => null)) as T
  }
  return (await response.json()) as T
}

export function apiGet<T>(path: string, options: GetOptions): Promise<T> {
  return request<T>(path, options)
}

/** Запрос с JSON-телом; изменяющие запросы несут CSRF-токен. */
export function apiSend<T>(
  method: 'POST' | 'PUT' | 'PATCH' | 'DELETE',
  path: string,
  body: unknown,
  options: GetOptions,
): Promise<T> {
  return request<T>(path, options, {
    method,
    headers: body === undefined ? {} : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
}

/** POST файла как есть (фото в админке): тип — из самого файла. */
export function apiUpload<T>(path: string, file: Blob, options: GetOptions): Promise<T> {
  return request<T>(path, options, {
    method: 'POST',
    headers: { 'Content-Type': file.type || 'application/octet-stream' },
    body: file,
  })
}

/** POST с JSON-телом (подбор и действия входа). */
export function apiPost<T>(path: string, body: unknown, options: GetOptions): Promise<T> {
  return apiSend<T>('POST', path, body, options)
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}
