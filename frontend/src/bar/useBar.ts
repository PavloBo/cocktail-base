import { useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { apiGet, apiSend } from '../api/client'
import { useSession } from '../auth/session'
import type { Language } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'
import { BAR_KEY, type BarState } from '../personal/api'
import { type Bar, MAX_BAR_SIZE, useGuestBar } from './barStore'

const EMPTY: readonly string[] = []

/**
 * «Мой бар»: у гостя — в localStorage, у вошедшего — на сервере (SPEC §2).
 * Интерфейс один, компоненты не знают, где лежит бар.
 */
export function useBar(): Bar {
  const session = useSession()
  const user = session.data?.user ?? null
  const guest = useGuestBar()
  const server = useServerBar(user !== null)
  return user ? server : guest
}

// Запросы бара уходят по очереди: иначе «добавить» и «убрать» одного ингредиента
// могли бы обработаться на сервере в обратном порядке. Ответ последнего запроса —
// итоговое состояние; промежуточные ответы не перезаписывают то, что уже показано.
let queue: Promise<unknown> = Promise.resolve()
let pending = 0

function sendInOrder(
  queryClient: QueryClient,
  next: readonly string[],
  send: () => Promise<BarState>,
): void {
  void queryClient.cancelQueries({ queryKey: BAR_KEY })
  queryClient.setQueryData(BAR_KEY, next)
  pending += 1
  queue = queue
    .then(send)
    .then((state) => {
      if (pending === 1) queryClient.setQueryData(BAR_KEY, state.ingredients)
    })
    .catch(() => queryClient.invalidateQueries({ queryKey: BAR_KEY }))
    .finally(() => {
      pending -= 1
    })
}

function useServerBar(enabled: boolean): Bar {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const query = useQuery({
    queryKey: BAR_KEY,
    queryFn: ({ signal }) =>
      apiGet<BarState>('/me/bar', { language, signal }).then((state) => state.ingredients),
    enabled,
    staleTime: 60_000,
  })
  const slugs = query.data ?? EMPTY

  const current = useCallback(
    () => queryClient.getQueryData<readonly string[]>(BAR_KEY) ?? EMPTY,
    [queryClient],
  )
  const send = useCallback(
    (method: 'PUT' | 'DELETE', path: string, body: unknown, language: Language) => () =>
      apiSend<BarState>(method, path, body, { language }),
    [],
  )
  const add = useCallback(
    (slug: string) => {
      const bar = current()
      if (bar.includes(slug) || bar.length >= MAX_BAR_SIZE) return
      sendInOrder(
        queryClient,
        [...bar, slug],
        send('PUT', `/me/bar/${encodeURIComponent(slug)}`, undefined, language),
      )
    },
    [current, queryClient, send, language],
  )
  const remove = useCallback(
    (slug: string) => {
      sendInOrder(
        queryClient,
        current().filter((item) => item !== slug),
        send('DELETE', `/me/bar/${encodeURIComponent(slug)}`, undefined, language),
      )
    },
    [current, queryClient, send, language],
  )
  const restore = useCallback(
    (next: readonly string[]) => {
      const slugs = [...new Set(next)].slice(0, MAX_BAR_SIZE)
      sendInOrder(queryClient, slugs, send('PUT', '/me/bar', { ingredients: slugs }, language))
    },
    [queryClient, send, language],
  )
  const clear = useCallback(() => restore([]), [restore])
  const toggle = useCallback(
    (slug: string) => (current().includes(slug) ? remove(slug) : add(slug)),
    [current, add, remove],
  )
  const has = useCallback((slug: string) => slugs.includes(slug), [slugs])

  return useMemo(
    () => ({
      slugs,
      has,
      isFull: slugs.length >= MAX_BAR_SIZE,
      toggle,
      add,
      remove,
      clear,
      restore,
    }),
    [slugs, has, toggle, add, remove, clear, restore],
  )
}
