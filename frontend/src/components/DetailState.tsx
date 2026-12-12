import type { ReactNode } from 'react'
import { AgeGated } from '../age-gate/AgeGated'
import { ApiError } from '../api/client'
import { NotFoundPage } from '../pages/NotFoundPage'
import { Loading, LoadError } from './QueryState'

interface Props {
  isPending: boolean
  /** Данные есть — показываем их, даже если фоновое обновление не удалось. */
  hasData: boolean
  error: unknown
  onRetry: () => void
  children: () => ReactNode
}

/**
 * Состояния карточки (коктейль, ингредиент): загрузка, 404, 451 — гейт 18+ (после
 * подтверждения ключ запроса меняется и карточка загружается сама), прочие ошибки.
 */
export function DetailState({ isPending, hasData, error, onRetry, children }: Props) {
  if (hasData) return children()
  if (error instanceof ApiError && error.ageGate) return <AgeGated isAlcoholic>{null}</AgeGated>
  if (error instanceof ApiError && error.status === 404) return <NotFoundPage />
  if (error) return <LoadError onRetry={onRetry} />
  if (isPending) return <Loading />
  return children()
}
