import { useTranslation } from 'react-i18next'

/** «18+» на карточках алкогольных коктейлей и ингредиентов. */
export function AlcoholBadge() {
  const { t } = useTranslation()
  return (
    <span
      title={t('common.alcoholBadgeLabel')}
      className="rounded-full border border-border bg-surface/90 px-2 py-0.5 text-xs font-medium text-muted"
    >
      <span aria-hidden="true">{t('common.alcoholBadge')}</span>
      <span className="sr-only">{t('common.alcoholBadgeLabel')}</span>
    </span>
  )
}

/** Значок у названия, которое показано не на языке интерфейса. */
export function FallbackMark({ show }: { show: boolean }) {
  const { t } = useTranslation()
  if (!show) return null
  return (
    <abbr
      title={t('common.nameFallback')}
      className="ml-1 align-super text-xs text-muted no-underline"
    >
      EN
    </abbr>
  )
}
