import { useTranslation } from 'react-i18next'

export function Loading() {
  const { t } = useTranslation()
  return (
    <p role="status" className="py-12 text-center text-muted">
      {t('common.loading')}
    </p>
  )
}

export function LoadError({ onRetry }: { onRetry: () => void }) {
  const { t } = useTranslation()
  return (
    <div role="alert" className="py-12 text-center">
      <p className="text-muted">{t('common.loadError')}</p>
      <button type="button" onClick={onRetry} className="btn btn-secondary mt-4">
        {t('common.retry')}
      </button>
    </div>
  )
}
