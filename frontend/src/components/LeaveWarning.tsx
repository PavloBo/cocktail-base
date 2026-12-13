import { useEffect, useRef } from 'react'
import { useTranslation } from 'react-i18next'

/** «Есть несохранённые изменения»: остаться или уйти (формы рецепта и админки). */
export function LeaveWarning({ onLeave, onStay }: { onLeave: () => void; onStay: () => void }) {
  const { t } = useTranslation()
  const stay = useRef<HTMLButtonElement>(null)
  useEffect(() => stay.current?.focus(), [])
  return (
    <div
      role="alert"
      className="flex flex-wrap items-center gap-3 rounded-xl border border-warning/50 px-3 py-2 text-sm"
    >
      <span>{t('recipes.unsaved')}</span>
      <button ref={stay} type="button" onClick={onStay} className="btn btn-secondary px-3 py-1">
        {t('recipes.stay')}
      </button>
      <button type="button" onClick={onLeave} className="link text-warning">
        {t('recipes.leave')}
      </button>
    </div>
  )
}
