import type { QueryClient } from '@tanstack/react-query'
import { useSyncExternalStore } from 'react'
import { ApiError } from '../api/client'

/**
 * Записи серверного бара: по очереди, с «поколением» пользователя.
 *
 * - Запросы уходят по одному: иначе «добавить» и «убрать» одного ингредиента могли
 *   бы обработаться в обратном порядке. Ответ последнего — итоговое состояние.
 * - Выход или смена пользователя начинает новое поколение: запросы прошлого
 *   пользователя из очереди не уходят (с cookie следующего они изменили бы его бар),
 *   а их ответы не попадают в кеш.
 * - Ошибка записи (бар полон в другой вкладке, сеть) сообщается в интерфейсе.
 */

export const BAR_KEY = ['me', 'bar'] as const

export type BarWriteError = 'bar_full' | 'failed'

let generation = 0
let queue: Promise<unknown> = Promise.resolve()
let pending = 0

let lastError: BarWriteError | null = null
const errorListeners = new Set<() => void>()

function setError(error: BarWriteError | null) {
  if (lastError === error) return
  lastError = error
  for (const listener of errorListeners) listener()
}

/**
 * Номер «поколения» пользователя. Любой личный запрос запоминает его до отправки и
 * не пишет ответ в кеш, если номер сменился: ответ — уже про прежнего пользователя.
 */
export function sessionGeneration(): number {
  return generation
}

/** Выход, потеря сессии, смена пользователя: забыть всё, что делал прежний. */
export function resetBarSync(): void {
  generation += 1
  queue = Promise.resolve()
  pending = 0
  setError(null)
}

/** Дождаться отправки уже начатых записей (перед запросами, которые читают бар). */
export function barSettled(): Promise<void> {
  return queue.then(() => undefined)
}

export function sendBarWrite<T extends { ingredients: string[] }>(
  queryClient: QueryClient,
  next: readonly string[],
  send: () => Promise<T>,
): void {
  const mine = generation
  const current = () => mine === generation
  void queryClient.cancelQueries({ queryKey: BAR_KEY })
  queryClient.setQueryData(BAR_KEY, next)
  setError(null)
  pending += 1
  queue = queue
    .then(() => (current() ? send() : null))
    .then((state) => {
      if (state && current() && pending === 1) queryClient.setQueryData(BAR_KEY, state.ingredients)
    })
    .catch((error: unknown) => {
      if (!current()) return
      setError(error instanceof ApiError && error.detail === 'bar_full' ? 'bar_full' : 'failed')
      void queryClient.invalidateQueries({ queryKey: BAR_KEY })
    })
    .finally(() => {
      if (current()) pending -= 1
    })
}

function subscribe(listener: () => void) {
  errorListeners.add(listener)
  return () => errorListeners.delete(listener)
}

/** Последняя ошибка записи бара и «закрыть» её. */
export function useBarWriteError(): [BarWriteError | null, () => void] {
  const error = useSyncExternalStore(
    subscribe,
    () => lastError,
    () => null,
  )
  return [error, () => setError(null)]
}
