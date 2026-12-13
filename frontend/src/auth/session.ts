import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useMemo } from 'react'
import { apiGet, apiSend, onSessionLost, onViewerChanged, refreshSession } from '../api/client'
import { forgetGuestBar } from '../bar/barStore'
import { BAR_KEY, resetBarSync, sessionGeneration } from '../bar/serverBarSync'
import type { Language } from '../i18n/languages'
import { useLanguage } from '../i18n/useLanguage'

export interface Profile {
  id: number
  email: string
  display_name: string | null
  role: 'user' | 'admin'
  locale: Language
  theme: 'auto' | 'light' | 'dark'
  units: 'ml' | 'oz'
  email_verified: boolean
  age_confirmed: boolean
  has_password: boolean
  providers: string[]
  created_at: string
}

interface SessionState {
  user: Profile | null
  can_refresh: boolean
  csrf_token: string
  google: boolean
}

export const SESSION_KEY = ['session'] as const

export interface Session {
  user: Profile | null
  /** Настроен ли вход через Google. */
  google: boolean
}

async function fetchSession(language: Language, signal?: AbortSignal): Promise<Session> {
  const state = await apiGet<SessionState>('/auth/me', { language, signal })
  // Access-токен истёк, refresh-cookie есть: обновляем сессию и спрашиваем снова.
  if (!state.user && state.can_refresh && (await refreshSession())) {
    const again = await apiGet<SessionState>('/auth/me', { language, signal })
    return { user: again.user, google: again.google }
  }
  return { user: state.user, google: state.google }
}

/** Кто вошёл: профиль или null (гость). */
export function useSession() {
  const language = useLanguage()
  return useQuery({
    queryKey: SESSION_KEY,
    queryFn: ({ signal }) => fetchSession(language, signal),
    staleTime: 5 * 60_000,
    retry: false,
  })
}

export function useUser(): Profile | null {
  return useSession().data?.user ?? null
}

/**
 * Личные данные (бар, избранное, оценки, покупки, свои рецепты) из кеша — прочь,
 * и ответы «для вошедшего» (ключ кончается его id): на общем устройстве им не место.
 */
function dropPersonalData(queryClient: ReturnType<typeof useQueryClient>) {
  // Сначала очередь записей бара: её ответы не должны вернуть кеш прежнего пользователя.
  resetBarSync()
  queryClient.removeQueries({
    predicate: ({ queryKey }) =>
      queryKey[0] === 'me' || typeof queryKey[queryKey.length - 1] === 'number',
  })
}

/** Сессия кончилась на сервере (выход на другом устройстве, смена пароля) — выходим и здесь. */
export function useSessionLost() {
  const queryClient = useQueryClient()
  useEffect(
    () =>
      onSessionLost(() => {
        queryClient.setQueryData<Session>(SESSION_KEY, (old) =>
          old?.user ? { ...old, user: null } : old,
        )
        dropPersonalData(queryClient)
      }),
    [queryClient],
  )
  // В соседней вкладке вошли под другим аккаунтом: прежний пользователь здесь
  // больше не вошедший (пока ждём ответа — гость, без чужих записей), а кто
  // теперь — спросим сервер.
  useEffect(
    () =>
      onViewerChanged(() => {
        queryClient.setQueryData<Session>(SESSION_KEY, (old) =>
          old?.user ? { ...old, user: null } : old,
        )
        dropPersonalData(queryClient)
        void queryClient.invalidateQueries({ queryKey: SESSION_KEY })
      }),
    [queryClient],
  )
}

/** Действия с сессией: результат (профиль или выход) сразу кладётся в кеш. */
export function useAuthActions() {
  const queryClient = useQueryClient()
  const language = useLanguage()
  const setUser = useCallback(
    async (user: Profile | null) => {
      // Запрос сессии, ушедший раньше (например, при открытии страницы), не должен
      // вернуться позже и затереть только что вошедшего пользователя. Ждём отмены:
      // её откат состояния асинхронный и иначе затёр бы запись ниже.
      await queryClient.cancelQueries({ queryKey: SESSION_KEY })
      // Вошёл другой (или вышел) — личные данные прежнего не должны ему достаться.
      const previous = queryClient.getQueryData<Session>(SESSION_KEY)?.user?.id ?? null
      if (previous !== (user?.id ?? null)) dropPersonalData(queryClient)
      queryClient.setQueryData<Session>(SESSION_KEY, (old) => ({
        google: old?.google ?? false,
        user,
      }))
    },
    [queryClient],
  )
  const send = useCallback(
    <T>(method: 'POST' | 'PATCH' | 'DELETE', path: string, body?: unknown) =>
      apiSend<T>(method, path, body, { language }),
    [language],
  )

  return useMemo(
    () => ({
      setUser,
      async login(email: string, password: string) {
        await setUser(await send<Profile>('POST', '/auth/login', { email, password }))
      },
      register(email: string, password: string, displayName: string) {
        return send<unknown>('POST', '/auth/register', {
          email,
          password,
          display_name: displayName.trim() || null,
          locale: language,
        })
      },
      resendVerification(email: string) {
        return send<unknown>('POST', '/auth/resend-verification', { email, locale: language })
      },
      async verifyEmail(token: string) {
        await setUser(await send<Profile>('POST', '/auth/verify-email', { token }))
      },
      forgotPassword(email: string) {
        return send<unknown>('POST', '/auth/forgot-password', { email, locale: language })
      },
      async resetPassword(token: string, password: string) {
        await setUser(await send<Profile>('POST', '/auth/reset-password', { token, password }))
      },
      async logout() {
        await send<unknown>('POST', '/auth/logout').catch(() => undefined)
        await setUser(null)
        dropPersonalData(queryClient)
        forgetGuestBar()
      },
      async updateProfile(
        changes: Partial<Pick<Profile, 'display_name' | 'locale' | 'theme' | 'units'>>,
      ) {
        await setUser(await send<Profile>('PATCH', '/me', changes))
      },
      async changePassword(currentPassword: string | null, newPassword: string) {
        await setUser(
          await send<Profile>('POST', '/me/password', {
            current_password: currentPassword,
            new_password: newPassword,
          }),
        )
      },
      async confirmAge() {
        await setUser(await send<Profile>('POST', '/me/age-confirmation'))
      },
      async deleteAccount(confirmation: { password: string } | { email: string }) {
        await send<unknown>('DELETE', '/me', confirmation)
        await setUser(null)
        dropPersonalData(queryClient)
        forgetGuestBar()
      },
      /** Гостевой бар — в аккаунт; ответ (весь серверный бар) сразу в кеш. */
      async mergeBar(ingredients: readonly string[]) {
        const since = sessionGeneration()
        const state = await send<{ ingredients: string[] }>('POST', '/me/bar/merge', {
          ingredients,
        })
        // Пока шёл перенос, могли выйти или войти другим: бар уже не этого пользователя.
        if (sessionGeneration() !== since) return
        await queryClient.cancelQueries({ queryKey: BAR_KEY })
        queryClient.setQueryData(BAR_KEY, state.ingredients)
      },
    }),
    [setUser, send, language, queryClient],
  )
}

/** Путь «куда вернуться» — только на этом сайте (не «//evil.example»). */
export function safeNext(next: string | null, fallback: string): string {
  return next && next.startsWith('/') && !next.startsWith('//') && !next.startsWith('/\\')
    ? next
    : fallback
}

/** Адрес начала входа через Google (переход на сервер, не fetch). */
export function googleLoginUrl(language: Language, next: string): string {
  const query = new URLSearchParams({ lang: language, next })
  return `/api/v1/auth/google/login?${query.toString()}`
}

/** Код ошибки API (detail-строка) или null. */
export function errorCode(error: unknown): string | null {
  if (error && typeof error === 'object' && 'detail' in error) {
    const { detail } = error as { detail: unknown }
    if (typeof detail === 'string') return detail
  }
  if (error && typeof error === 'object' && 'status' in error) {
    const { status } = error as { status: number }
    if (status === 422) return 'invalid_input'
    if (status === 429) return 'too_many_requests'
  }
  return error ? 'unknown' : null
}
