import { useTranslation } from 'react-i18next'
import { useAgeGate } from '../age-gate/context'

/** «Сейчас показаны только безалкогольные · Показать алкогольные» — пока нет 18+. */
export function AlcoholHiddenNotice() {
  const { t } = useTranslation()
  const { status, requestConfirmation } = useAgeGate()
  if (status === 'confirmed') return null
  return (
    <p className="flex flex-wrap gap-x-3 text-sm text-muted">
      <span>{t('home.alcoholHidden')}</span>
      <button type="button" onClick={requestConfirmation} className="link">
        {t('home.showAlcohol')}
      </button>
    </p>
  )
}
