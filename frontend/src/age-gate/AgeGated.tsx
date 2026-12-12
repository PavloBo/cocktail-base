import { useEffect, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { needsAgeGate } from './ageGate'
import { useAgeGate } from './context'

interface Props {
  isAlcoholic: boolean
  children: ReactNode
}

/**
 * Обёртка для алкогольного контента (карточка коктейля, ингредиента, ответ API 451).
 * Без подтверждения показывает заглушку; если ещё не спрашивали — сразу открывает модалку.
 */
export function AgeGated({ isAlcoholic, children }: Props) {
  const { t } = useTranslation()
  const { status, requestConfirmation, dismiss } = useAgeGate()
  const gated = needsAgeGate(isAlcoholic, status)

  useEffect(() => {
    if (gated && status === 'unknown') requestConfirmation()
  }, [gated, status, requestConfirmation])

  // Ушли со страницы с алкогольным контентом — вопрос больше не нужен.
  useEffect(() => dismiss, [dismiss])

  if (!gated) return children

  return (
    <section className="mx-auto max-w-md rounded-2xl border border-border bg-surface p-6 text-center">
      <h2 className="text-lg font-semibold">{t('ageGate.hiddenTitle')}</h2>
      <p className="mt-2 text-muted">{t('ageGate.hiddenText')}</p>
      <button type="button" onClick={requestConfirmation} className="btn btn-primary mt-4">
        {t('ageGate.confirmAge')}
      </button>
    </section>
  )
}
