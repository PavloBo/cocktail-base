import { useCallback, useSyncExternalStore } from 'react'
import { readStorage, STORAGE_KEYS, writeStorage } from '../lib/storage'

// Бар гостя — список slug ингредиентов в localStorage (SPEC §4.9). slug, а не id:
// переживает пересборку базы. Вкладки синхронизируются через событие storage.

/** Как MAX_BAR_SIZE в API. */
export const MAX_BAR_SIZE = 100
/** Группы подбора: сколько ингредиентов не хватает (как max_missing в API). */
export const MATCH_GROUPS = [0, 1, 2] as const
const SLUG = /^[a-z0-9]+(?:-[a-z0-9]+)*$/
const EMPTY: readonly string[] = []

export function parseBar(raw: string | null): readonly string[] {
  if (!raw) return EMPTY
  try {
    const value: unknown = JSON.parse(raw)
    if (!Array.isArray(value)) return EMPTY
    const slugs = value.filter(
      (item): item is string => typeof item === 'string' && item.length <= 100 && SLUG.test(item),
    )
    return [...new Set(slugs)].slice(0, MAX_BAR_SIZE)
  } catch {
    return EMPTY
  }
}

const listeners = new Set<() => void>()
let cachedRaw: string | null | undefined
let cached: readonly string[] = EMPTY
// Бар в памяти, если localStorage не принял запись (запрещён, переполнен):
// тогда он живёт до перезагрузки страницы. undefined — хранилище работает.
let memory: string | null | undefined

function snapshot(): readonly string[] {
  const raw = memory !== undefined ? memory : readStorage(STORAGE_KEYS.bar)
  // Тот же текст — тот же массив: useSyncExternalStore требует стабильный снимок.
  if (raw !== cachedRaw) {
    cachedRaw = raw
    cached = parseBar(raw)
  }
  return cached
}

function subscribe(listener: () => void): () => void {
  listeners.add(listener)
  const onStorage = (event: StorageEvent) => {
    if (event.key === STORAGE_KEYS.bar || event.key === null) listener()
  }
  window.addEventListener('storage', onStorage)
  return () => {
    listeners.delete(listener)
    window.removeEventListener('storage', onStorage)
  }
}

function save(slugs: readonly string[]): void {
  const raw = slugs.length ? JSON.stringify(slugs) : null
  writeStorage(STORAGE_KEYS.bar, raw)
  // Проверяем, что записалось: при ошибке записи в хранилище осталось старое значение.
  memory = readStorage(STORAGE_KEYS.bar) === raw ? undefined : raw
  for (const listener of listeners) listener()
}

/** Текущий бар гостя вне React (перенос в аккаунт при входе). */
export function readBarSnapshot(): readonly string[] {
  return snapshot()
}

/** Что из гостевого бара ещё не перенесено в аккаунт `userId`. */
export function unmergedBar(userId: number): readonly string[] {
  let merged: unknown = null
  try {
    merged = JSON.parse(readStorage(STORAGE_KEYS.barMerged) ?? 'null')
  } catch {
    // испорченная запись — считаем, что ничего не перенесено
  }
  const done =
    merged && typeof merged === 'object' && 'user' in merged && merged.user === userId
      ? parseBar(JSON.stringify((merged as { slugs?: unknown }).slugs ?? []))
      : []
  return snapshot().filter((slug) => !done.includes(slug))
}

/** Запомнить, что эти ингредиенты уже в аккаунте `userId` (не переносить снова). */
export function markBarMerged(userId: number, slugs: readonly string[]): void {
  writeStorage(STORAGE_KEYS.barMerged, JSON.stringify({ user: userId, slugs }))
}

/** Выход или удаление аккаунта: бар этого браузера не достаётся следующему. */
export function forgetGuestBar(): void {
  save([])
  writeStorage(STORAGE_KEYS.barMerged, null)
}

/** Для тестов: забыть бар в памяти. */
export function resetBarMemory(): void {
  memory = undefined
  cachedRaw = undefined
}

export interface Bar {
  slugs: readonly string[]
  has: (slug: string) => boolean
  isFull: boolean
  toggle: (slug: string) => void
  add: (slug: string) => void
  remove: (slug: string) => void
  clear: () => void
  restore: (slugs: readonly string[]) => void
}

export function useBar(): Bar {
  const slugs = useSyncExternalStore(subscribe, snapshot, () => EMPTY)
  const add = useCallback((slug: string) => {
    const current = snapshot()
    if (!current.includes(slug) && current.length < MAX_BAR_SIZE) save([...current, slug])
  }, [])
  const remove = useCallback((slug: string) => {
    save(snapshot().filter((item) => item !== slug))
  }, [])
  const toggle = useCallback(
    (slug: string) => (snapshot().includes(slug) ? remove(slug) : add(slug)),
    [add, remove],
  )
  const clear = useCallback(() => save([]), [])
  const restore = useCallback((next: readonly string[]) => save(parseBar(JSON.stringify(next))), [])
  const has = useCallback((slug: string) => slugs.includes(slug), [slugs])
  return {
    slugs,
    has,
    isFull: slugs.length >= MAX_BAR_SIZE,
    toggle,
    add,
    remove,
    clear,
    restore,
  }
}
