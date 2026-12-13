import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useMemo } from 'react'
import { track } from '../analytics/track'
import { apiGet, apiSend } from '../api/client'
import { useSession } from '../auth/session'
import type { Language } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'
import { type Bar, MAX_BAR_SIZE, useGuestBar } from './barStore'
import { BAR_KEY, barSettled, sendBarWrite } from './serverBarSync'

interface BarState {
  ingredients: string[]
}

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
  return useTrackedAdds(user ? server : guest)
}

/** Статистика: какие ингредиенты добавляют в бары (только новые, не восстановление). */
function useTrackedAdds(bar: Bar): Bar {
  return useMemo(() => {
    const counted = (slug: string) => {
      if (!bar.has(slug) && !bar.isFull) track({ type: 'bar_add', ingredient: slug })
    }
    return {
      ...bar,
      add: (slug: string) => {
        counted(slug)
        bar.add(slug)
      },
      toggle: (slug: string) => {
        counted(slug)
        bar.toggle(slug)
      },
    }
  }, [bar])
}

function useServerBar(enabled: boolean): Bar {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const query = useQuery({
    queryKey: BAR_KEY,
    // Пока записи бара в пути, ответ GET был бы промежуточным состоянием.
    queryFn: async ({ signal }) => {
      await barSettled()
      const state = await apiGet<BarState>('/me/bar', { language, signal })
      return state.ingredients
    },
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
      sendBarWrite(
        queryClient,
        [...bar, slug],
        send('PUT', `/me/bar/${encodeURIComponent(slug)}`, undefined, language),
      )
    },
    [current, queryClient, send, language],
  )
  const remove = useCallback(
    (slug: string) => {
      sendBarWrite(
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
      sendBarWrite(queryClient, slugs, send('PUT', '/me/bar', { ingredients: slugs }, language))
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
