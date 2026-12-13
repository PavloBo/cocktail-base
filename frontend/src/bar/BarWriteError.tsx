import { useTranslation } from 'react-i18next'
import { MAX_BAR_SIZE } from './barStore'
import { useBarWriteError } from './serverBarSync'

/** Изменение серверного бара не сохранилось: отметка откатилась — объясняем почему. */
export function BarWriteError() {
  const { t } = useTranslation()
  const [error, dismiss] = useBarWriteError()
  return (
    <div role="alert" className="empty:hidden">
      {error && (
        <p className="flex flex-wrap items-center gap-x-3 rounded-xl border border-warning/50 px-3 py-2 text-sm">
          <span className="text-warning">
            {error === 'bar_full' ? t('bar.full', { max: MAX_BAR_SIZE }) : t('bar.saveFailed')}
          </span>
          <button type="button" onClick={dismiss} className="link">
            {t('bar.dismiss')}
          </button>
        </p>
      )}
    </div>
  )
}
