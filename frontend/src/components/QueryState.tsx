import { useTranslation } from 'react-i18next'

export function Loading() {
  const { t } = useTranslation()
  return (
    <p role="status" className="py-12 text-center text-muted">
      {t('common.loading')}
    </p>
  )
}

/**
 * Скелетон сетки карточек на время загрузки: место под результаты занято сразу,
 * и страница не прыгает, когда они приходят. Для чтения с экрана — «Загрузка…».
 */
export function CardsSkeleton({ count = 8 }: { count?: number }) {
  const { t } = useTranslation()
  return (
    <div role="status">
      <span className="sr-only">{t('common.loading')}</span>
      <ul
        aria-hidden="true"
        className="grid grid-cols-1 gap-4 min-[420px]:grid-cols-2 md:grid-cols-3 lg:grid-cols-4"
      >
        {Array.from({ length: count }, (_, index) => (
          <li
            key={index}
            className="overflow-hidden rounded-2xl border border-border bg-surface motion-safe:animate-pulse"
          >
            <div className="aspect-square w-full bg-border/40" />
            <div className="flex flex-col gap-2 p-3">
              <div className="h-4 w-3/4 rounded bg-border/60" />
              <div className="h-3 w-1/2 rounded bg-border/40" />
            </div>
          </li>
        ))}
      </ul>
    </div>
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
