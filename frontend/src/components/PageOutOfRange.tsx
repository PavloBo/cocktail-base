import { useTranslation } from 'react-i18next'

/** Страница за последней (старая ссылка, фильтр сузил выдачу): предлагаем вернуться. */
export function PageOutOfRange({ onFirst }: { onFirst: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="py-12 text-center">
      <p className="text-muted">{t('pagination.outOfRange')}</p>
      <button type="button" onClick={onFirst} className="btn btn-secondary mt-4">
        {t('pagination.first')}
      </button>
    </div>
  )
}
